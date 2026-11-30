# import argparse
# import json
# import os
# import shutil
# import tempfile
# import unicodedata
# from pathlib import Path

# from langchain.schema import Document
# from langchain_community.vectorstores import FAISS
# from langchain_ollama import OllamaEmbeddings


# PROJECT_DIR = Path(__file__).resolve().parent
# JSON_DATA_DIR = PROJECT_DIR / "json_data"
# EXTRA_SOURCE_FILES = [PROJECT_DIR / "RUPPFEE.json"]
# INDEX_DIR = PROJECT_DIR / "current_vectorDB"
# EMBEDDING_MODEL = "nomic-embed-text"


# def to_text(value):
#     if value is None or value == "" or value == [] or value == {}:
#         return ""
#     if isinstance(value, (list, dict)):
#         return json.dumps(value, ensure_ascii=False)
#     return str(value).strip()


# def question_key(question):
#     normalized = unicodedata.normalize("NFKC", question)
#     return " ".join(normalized.split()).casefold()


# def iter_qa_entries(value):
#     if isinstance(value, dict):
#         keys = {str(key).strip().casefold(): key for key in value}
#         if "question" in keys and "answer" in keys:
#             yield value[keys["question"]], value[keys["answer"]]
#             return
#         for child in value.values():
#             yield from iter_qa_entries(child)
#     elif isinstance(value, list):
#         for child in value:
#             yield from iter_qa_entries(child)


# def discover_source_files():
#     if not JSON_DATA_DIR.is_dir():
#         raise FileNotFoundError(f"Q&A data directory not found: {JSON_DATA_DIR}")

#     files = sorted(JSON_DATA_DIR.rglob("*.json"))
#     files.extend(path for path in EXTRA_SOURCE_FILES if path.is_file())
#     return files


# def source_label(file_path):
#     try:
#         return str(file_path.relative_to(PROJECT_DIR))
#     except ValueError:
#         return file_path.name


# def collect_documents(source_files, skip_invalid_files=False):
#     groups = {}
#     invalid_files = []
#     empty_files = []
#     skipped_records = 0
#     raw_records = 0

#     for file_path in source_files:
#         try:
#             source_text = file_path.read_text(encoding="utf-8")
#             if not source_text.strip():
#                 empty_files.append(str(file_path))
#                 continue
#             data = json.loads(source_text)
#         except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
#             invalid_files.append(f"{file_path}: {exc}")
#             continue

#         label = source_label(file_path)
#         for raw_question, raw_answer in iter_qa_entries(data):
#             question = to_text(raw_question)
#             answer = to_text(raw_answer)
#             if not question or not answer:
#                 skipped_records += 1
#                 continue

#             raw_records += 1
#             key = question_key(question)
#             group = groups.setdefault(
#                 key,
#                 {
#                     "question": question,
#                     "answers": {},
#                     "source_files": set(),
#                 },
#             )
#             group["source_files"].add(label)
#             answer_key = question_key(answer)
#             answer_group = group["answers"].setdefault(
#                 answer_key,
#                 {"answer": answer, "source_files": set()},
#             )
#             answer_group["source_files"].add(label)

#     if invalid_files and not skip_invalid_files:
#         details = "\n".join(f"- {item}" for item in invalid_files)
#         raise ValueError(
#             "Some source JSON files are invalid, so no index was built:\n"
#             f"{details}\nFix them or rerun with --skip-invalid-files to exclude them."
#         )

#     documents = []
#     conflict_count = 0
#     for group in groups.values():
#         answer_groups = list(group["answers"].values())
#         if len(answer_groups) > 1:
#             conflict_count += 1
#             answer = "\n\n".join(
#                 f"From {', '.join(sorted(item['source_files']))}:\n{item['answer']}"
#                 for item in answer_groups
#             )
#         else:
#             answer = answer_groups[0]["answer"]

#         source_files_for_question = sorted(group["source_files"])
#         documents.append(
#             Document(
#                 page_content=group["question"],
#                 metadata={
#                     "question": group["question"],
#                     "answer": answer,
#                     "source_files": source_files_for_question,
#                     "source_file": source_files_for_question[0],
#                 },
#             )
#         )

#     stats = {
#         "source_files": len(source_files),
#         "records": raw_records,
#         "unique_questions": len(documents),
#         "duplicates_removed": raw_records - len(documents),
#         "conflicting_questions": conflict_count,
#         "incomplete_records_skipped": skipped_records,
#         "empty_files": empty_files,
#         "invalid_files": invalid_files,
#     }
#     return documents, stats


# def make_backup_path(index_dir):
#     backup_dir = Path(
#         tempfile.mkdtemp(prefix=f"{index_dir.name}.backup-", dir=index_dir.parent)
#     )
#     backup_dir.rmdir()
#     return backup_dir


# def publish_staged_index(staged_index, index_dir):
#     if not index_dir.exists():
#         os.replace(staged_index, index_dir)
#         return None
#     if not index_dir.is_dir():
#         raise NotADirectoryError(f"Index path is not a directory: {index_dir}")

#     backup_dir = make_backup_path(index_dir)
#     os.replace(index_dir, backup_dir)
#     try:
#         os.replace(staged_index, index_dir)
#     except OSError:
#         os.replace(backup_dir, index_dir)
#         raise
#     return backup_dir


# def remove_old_backups(index_dir):
#     removed = []
#     for backup_dir in sorted(
#         index_dir.parent.glob(f"{index_dir.name}.backup-*")
#     ):
#         if backup_dir.is_symlink():
#             backup_dir.unlink()
#             removed.append(backup_dir)
#         elif backup_dir.is_dir():
#             shutil.rmtree(backup_dir)
#             removed.append(backup_dir)
#     return removed


# def build_index(documents, index_dir, embedding_model):
#     if not documents:
#         raise ValueError("No valid Q&A records found; current index was not changed.")

#     with tempfile.TemporaryDirectory(
#         prefix=f".{index_dir.name}-staging-", dir=index_dir.parent
#     ) as temporary_dir:
#         staged_index = Path(temporary_dir) / index_dir.name
#         vector_store = FAISS.from_documents(documents, embedding_model)
#         vector_store.save_local(str(staged_index))

#         verified_store = FAISS.load_local(
#             str(staged_index),
#             embeddings=embedding_model,
#             allow_dangerous_deserialization=True,
#         )
#         expected_count = len(documents)
#         if len(verified_store.docstore._dict) != expected_count:
#             raise RuntimeError(
#                 f"Staging validation failed: expected {expected_count} records, "
#                 f"found {len(verified_store.docstore._dict)}."
#             )

#         verified_questions = {
#             question_key(document.metadata.get("question", "")): document
#             for document in verified_store.docstore._dict.values()
#         }
#         for document in documents:
#             key = question_key(document.metadata["question"])
#             indexed = verified_questions.get(key)
#             if (
#                 indexed is None
#                 or indexed.page_content != document.metadata["question"]
#                 or indexed.metadata.get("answer") != document.metadata["answer"]
#             ):
#                 raise RuntimeError(
#                     f"Staging validation failed for question: "
#                     f"{document.metadata['question']}"
#                 )

#         return publish_staged_index(staged_index, index_dir)


# def main():
#     parser = argparse.ArgumentParser(
#         description="Rebuild current_vectorDB from all local Q&A JSON files."
#     )
#     parser.add_argument(
#         "--dry-run",
#         action="store_true",
#         help="List record counts and data issues without generating embeddings.",
#     )
#     parser.add_argument(
#         "--skip-invalid-files",
#         action="store_true",
#         help="Exclude invalid JSON files instead of aborting the rebuild.",
#     )
#     parser.add_argument(
#         "--yes",
#         action="store_true",
#         help="Rebuild without the interactive confirmation prompt.",
#     )
#     parser.add_argument(
#         "--delete-old-data",
#         action="store_true",
#         help="After a successful rebuild, delete all current_vectorDB backup directories.",
#     )
#     args = parser.parse_args()

#     source_files = discover_source_files()
#     documents, stats = collect_documents(
#         source_files,
#         skip_invalid_files=args.skip_invalid_files or args.dry_run,
#     )
#     print(f"Source JSON files: {stats['source_files']}")
#     print(f"Valid Q&A records: {stats['records']}")
#     print(f"Unique questions: {stats['unique_questions']}")
#     print(f"Exact duplicate questions removed: {stats['duplicates_removed']}")
#     print(f"Questions with multiple distinct answers: {stats['conflicting_questions']}")
#     print(f"Incomplete records skipped: {stats['incomplete_records_skipped']}")
#     for empty_file in stats["empty_files"]:
#         print(f"Empty source skipped (contains no records): {empty_file}")
#     for invalid_file in stats["invalid_files"]:
#         print(f"Invalid JSON excluded: {invalid_file}")

#     if args.dry_run:
#         print("Dry run only; current_vectorDB was not changed.")
#         return

#     if not args.yes:
#         confirmation = input(
#             f"This will replace {INDEX_DIR} with a rebuilt index. "
#             + (
#                 "All old index backups will also be deleted. "
#                 if args.delete_old_data
#                 else "The old index will be backed up. "
#             )
#             + "Type REBUILD to continue: "
#         )
#         if confirmation != "REBUILD":
#             print("Cancelled; current_vectorDB was not changed.")
#             return

#     backup_dir = build_index(
#         documents,
#         INDEX_DIR,
#         OllamaEmbeddings(model=EMBEDDING_MODEL),
#     )
#     print(f"Rebuilt {INDEX_DIR} with {len(documents)} unique questions.")
#     if backup_dir:
#         print(f"Previous index backup: {backup_dir}")
#     if args.delete_old_data:
#         removed_backups = remove_old_backups(INDEX_DIR)
#         print(f"Deleted {len(removed_backups)} old vector index backup(s).")
#     print("Only questions were embedded; answers remain in document metadata.")
#     print("Reload the backend with POST /reload-vector-store.")


# if __name__ == "__main__":
#     main()



    
  
import argparse
import json
import os
import shutil
import tempfile
import unicodedata
from pathlib import Path

from langchain_core.documents import Document
from langchain_community.vectorstores import FAISS
from langchain_ollama import OllamaEmbeddings


PROJECT_DIR = Path(__file__).resolve().parent
JSON_DATA_DIR = PROJECT_DIR / "json_data"
EXTRA_SOURCE_FILES = [PROJECT_DIR / "RUPPFEE.json"]
INDEX_DIR = PROJECT_DIR / "current_vectorDB"
EMBEDDING_MODEL = "nomic-embed-text"


def to_text(value):
    if value is None or value == "" or value == [] or value == {}:
        return ""
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    return str(value).strip()


def question_key(question):
    normalized = unicodedata.normalize("NFKC", to_text(question))
    return " ".join(normalized.split()).casefold()


def iter_qa_entries(value):
    if isinstance(value, dict):
        keys = {str(key).strip().casefold(): key for key in value}
        if "question" in keys and "answer" in keys:
            yield value[keys["question"]], value[keys["answer"]]
            return

        for child in value.values():
            yield from iter_qa_entries(child)

    elif isinstance(value, list):
        for child in value:
            yield from iter_qa_entries(child)


def discover_source_files(folder=None):
    """
    Find JSON files recursively.

    --folder faculty_engineering
        searches json_data/faculty_engineering and all its subfolders.

    No --folder
        searches all json_data folders and includes EXTRA_SOURCE_FILES.
    """
    if not JSON_DATA_DIR.is_dir():
        raise FileNotFoundError(
            f"Q&A data directory not found: {JSON_DATA_DIR}"
        )

    root_dir = JSON_DATA_DIR.resolve()

    if folder:
        target_dir = (JSON_DATA_DIR / folder).resolve()

        # Ensure the selected path stays inside json_data.
        try:
            target_dir.relative_to(root_dir)
        except ValueError:
            raise ValueError("--folder must point to a folder inside json_data.")

        if not target_dir.is_dir():
            raise FileNotFoundError(
                f"Selected folder not found: {target_dir}"
            )
    else:
        target_dir = root_dir

    files = sorted(
        path for path in target_dir.rglob("*")
        if path.is_file() and path.suffix.lower() == ".json"
    )

    # Extra source files are included only when processing all data.
    # Selecting a folder means exactly that folder/subtree.
    if not folder:
        files.extend(
            path for path in EXTRA_SOURCE_FILES
            if path.is_file()
        )

    files = sorted(set(path.resolve() for path in files))

    if not files:
        raise FileNotFoundError(
            f"No JSON files found under: {target_dir}"
        )

    return files


def source_label(file_path):
    try:
        return str(file_path.resolve().relative_to(PROJECT_DIR.resolve()))
    except ValueError:
        return file_path.name


def collect_documents(source_files, skip_invalid_files=False):
    """
    Read Q&A JSON and group duplicate questions inside this selected batch.

    The question is embedded as page_content.
    The answer and source information are saved as metadata.
    """
    groups = {}
    invalid_files = []
    empty_files = []
    skipped_records = 0
    raw_records = 0

    for file_path in source_files:
        try:
            source_text = file_path.read_text(encoding="utf-8")
            if not source_text.strip():
                empty_files.append(source_label(file_path))
                continue
            data = json.loads(source_text)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            invalid_files.append(f"{source_label(file_path)}: {exc}")
            continue

        label = source_label(file_path)
        source_folder = str(Path(label).parent)

        for raw_question, raw_answer in iter_qa_entries(data):
            question = to_text(raw_question)
            answer = to_text(raw_answer)

            if not question or not answer:
                skipped_records += 1
                continue

            raw_records += 1
            key = question_key(question)

            group = groups.setdefault(
                key,
                {
                    "question": question,
                    "answers": {},
                    "source_files": set(),
                    "source_folders": set(),
                },
            )

            group["source_files"].add(label)
            group["source_folders"].add(source_folder)

            answer_key = question_key(answer)
            answer_group = group["answers"].setdefault(
                answer_key,
                {
                    "answer": answer,
                    "source_files": set(),
                },
            )
            answer_group["source_files"].add(label)

    if invalid_files and not skip_invalid_files:
        details = "\n".join(f"- {item}" for item in invalid_files)
        raise ValueError(
            "Some source JSON files are invalid, so no index was changed:\n"
            f"{details}\n"
            "Fix them or rerun with --skip-invalid-files."
        )

    documents = []
    conflict_count = 0

    for group in groups.values():
        answer_groups = list(group["answers"].values())

        if len(answer_groups) > 1:
            conflict_count += 1
            answer = "\n\n".join(
                f"From {', '.join(sorted(item['source_files']))}:\n"
                f"{item['answer']}"
                for item in answer_groups
            )
        else:
            answer = answer_groups[0]["answer"]

        source_files_for_question = sorted(group["source_files"])
        source_folders_for_question = sorted(group["source_folders"])

        documents.append(
            Document(
                page_content=group["question"],
                metadata={
                    "question": group["question"],
                    "answer": answer,
                    "source_files": source_files_for_question,
                    "source_folders": source_folders_for_question,
                    "source_file": source_files_for_question[0],
                },
            )
        )

    stats = {
        "source_files": len(source_files),
        "records": raw_records,
        "unique_questions": len(documents),
        "duplicates_removed": raw_records - len(documents),
        "conflicting_questions": conflict_count,
        "incomplete_records_skipped": skipped_records,
        "empty_files": empty_files,
        "invalid_files": invalid_files,
    }

    return documents, stats


def make_backup_path(index_dir):
    index_dir.parent.mkdir(parents=True, exist_ok=True)
    backup_dir = Path(
        tempfile.mkdtemp(
            prefix=f"{index_dir.name}.backup-",
            dir=index_dir.parent,
        )
    )
    backup_dir.rmdir()
    return backup_dir


def publish_staged_index(staged_index, index_dir):
    """
    Publish a completed staged index.
    Existing index is moved to a backup first.
    If publishing fails, restore the backup.
    """
    if not index_dir.exists():
        os.replace(staged_index, index_dir)
        return None

    if not index_dir.is_dir():
        raise NotADirectoryError(
            f"Index path is not a directory: {index_dir}"
        )

    backup_dir = make_backup_path(index_dir)
    os.replace(index_dir, backup_dir)

    try:
        os.replace(staged_index, index_dir)
    except OSError:
        os.replace(backup_dir, index_dir)
        raise

    return backup_dir


def remove_old_backups(index_dir):
    removed = []

    for backup_dir in sorted(
        index_dir.parent.glob(f"{index_dir.name}.backup-*")
    ):
        if backup_dir.is_symlink():
            backup_dir.unlink()
            removed.append(backup_dir)
        elif backup_dir.is_dir():
            shutil.rmtree(backup_dir)
            removed.append(backup_dir)

    return removed


def get_existing_question_keys(vector_store):
    """Return normalized question keys already stored in the FAISS index."""
    existing = set()

    for document in vector_store.docstore._dict.values():
        question = document.metadata.get(
            "question",
            document.page_content,
        )
        key = question_key(question)

        if key:
            existing.add(key)

    return existing


def build_index(
    documents,
    index_dir,
    embedding_model,
    reset=False,
):
    """
    Create the first FAISS index, or incrementally add new questions.

    Normal mode:
      - Load the existing index if present.
      - Skip questions already indexed.
      - Add only new questions.
      - Keep all previous vectors.

    --reset:
      - Build a fresh index using only the selected source data.
      - Back up the previous index before publishing the new one.
    """
    if not documents:
        raise ValueError(
            "No valid Q&A records found; current index was not changed."
        )

    index_dir = Path(index_dir)
    index_dir.parent.mkdir(parents=True, exist_ok=True)

    embeddings = (
        embedding_model
        if isinstance(embedding_model, OllamaEmbeddings)
        else OllamaEmbeddings(model=embedding_model)
    )

    faiss_file = index_dir / "index.faiss"
    pickle_file = index_dir / "index.pkl"

    has_faiss = faiss_file.is_file()
    has_pickle = pickle_file.is_file()

    if has_faiss != has_pickle:
        raise RuntimeError(
            f"Incomplete FAISS index at {index_dir}. "
            "Both index.faiss and index.pkl must exist. "
            "Restore a backup or use --reset."
        )

    if index_dir.exists() and not reset and not (has_faiss and has_pickle):
        raise RuntimeError(
            f"{index_dir} exists but is not a valid FAISS index. "
            "Check the folder or use --reset to replace it."
        )

    if has_faiss and has_pickle and not reset:
        print(f"Loading existing index: {index_dir}")

        vector_store = FAISS.load_local(
            str(index_dir),
            embeddings=embeddings,
            allow_dangerous_deserialization=True,
        )

        existing_keys = get_existing_question_keys(vector_store)

        new_documents = [
            document
            for document in documents
            if question_key(
                document.metadata.get("question", document.page_content)
            ) not in existing_keys
        ]

        print(f"Questions already in index: {len(existing_keys)}")
        print(f"New questions to add: {len(new_documents)}")

        if not new_documents:
            print("No new questions. Existing index was not changed.")
            return None, 0, vector_store.index.ntotal

        vector_store.add_documents(new_documents)
        added_count = len(new_documents)

    else:
        if reset:
            print("Reset mode: creating a fresh index from selected data.")
        else:
            print("No existing index found: creating the first index.")

        vector_store = FAISS.from_documents(documents, embeddings)
        added_count = len(documents)

    # Save to a staging directory first. The live index is untouched
    # unless saving and validation succeed.
    with tempfile.TemporaryDirectory(
        prefix=f".{index_dir.name}-staging-",
        dir=index_dir.parent,
    ) as temporary_dir:
        staged_index = Path(temporary_dir) / index_dir.name
        vector_store.save_local(str(staged_index))

        verified_store = FAISS.load_local(
            str(staged_index),
            embeddings=embeddings,
            allow_dangerous_deserialization=True,
        )

        expected_count = vector_store.index.ntotal
        actual_count = verified_store.index.ntotal

        if actual_count != expected_count:
            raise RuntimeError(
                f"Staging validation failed: expected {expected_count} "
                f"vectors, found {actual_count}."
            )

        backup_dir = publish_staged_index(staged_index, index_dir)

    return backup_dir, added_count, expected_count


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Incrementally embed selected JSON folders into one FAISS index."
        )
    )

    parser.add_argument(
        "--folder",
        type=str,
        default=None,
        help=(
            "Select a folder inside json_data. Supports nested paths, "
            "for example faculty_engineering/faculty_science."
        ),
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show JSON files and record counts without changing the index.",
    )

    parser.add_argument(
        "--skip-invalid-files",
        action="store_true",
        help="Skip invalid JSON files instead of stopping.",
    )

    parser.add_argument(
        "--yes",
        action="store_true",
        help="Run without asking for interactive confirmation.",
    )

    parser.add_argument(
        "--reset",
        action="store_true",
        help=(
            "Replace the current index with only the selected folder's data. "
            "The previous index is backed up."
        ),
    )

    parser.add_argument(
        "--delete-old-data",
        action="store_true",
        help=(
            "After a successful update, delete all current_vectorDB "
            "backup directories. This cannot be undone."
        ),
    )

    args = parser.parse_args()

    source_files = discover_source_files(args.folder)

    documents, stats = collect_documents(
        source_files,
        skip_invalid_files=args.skip_invalid_files or args.dry_run,
    )

    print("\n========== SOURCE ==========")
    print(f"Selected folder: {args.folder or '(all json_data)'}")
    print(f"Source JSON files: {stats['source_files']}")

    print("\n========== DATA SUMMARY ==========")
    print(f"Valid Q&A records: {stats['records']}")
    print(f"Unique questions in selected data: {stats['unique_questions']}")
    print(f"Exact duplicate questions in selected data: {stats['duplicates_removed']}")
    print(f"Questions with multiple distinct answers: {stats['conflicting_questions']}")
    print(f"Incomplete records skipped: {stats['incomplete_records_skipped']}")

    for empty_file in stats["empty_files"]:
        print(f"Empty source skipped: {empty_file}")

    for invalid_file in stats["invalid_files"]:
        print(f"Invalid JSON excluded: {invalid_file}")

    if args.dry_run:
        print("\nDry run only; current_vectorDB was not changed.")
        return

    if not documents:
        raise ValueError(
            "No valid Q&A records found; current_vectorDB was not changed."
        )

    if args.reset:
        print(
            "\nWARNING: --reset replaces the current index with data "
            "from the selected folder (or all data if no folder is selected)."
        )

    if not args.yes:
        action = "RESET" if args.reset else "UPDATE"
        confirmation = input(
            f"\nType {action} to continue: "
        ).strip()

        if confirmation != action:
            print("Cancelled; current_vectorDB was not changed.")
            return

    backup_dir, added_count, total_vectors = build_index(
        documents=documents,
        index_dir=INDEX_DIR,
        embedding_model=EMBEDDING_MODEL,
        reset=args.reset,
    )

    print("\n========== RESULT ==========")
    print(f"New questions embedded: {added_count}")
    print(f"Total vectors in FAISS: {total_vectors}")

    if backup_dir:
        print(f"Previous index backup: {backup_dir}")

    if args.delete_old_data:
        removed_backups = remove_old_backups(INDEX_DIR)
        print(
            f"Deleted {len(removed_backups)} old vector index backup(s)."
        )

    print("\nOnly questions are embedded.")
    print("Answers and source paths are stored in document metadata.")
    print("Reload your backend with POST /reload-vector-store.")
    print("Example:")
    print("curl -X POST http://localhost:8000/reload-vector-store")


if __name__ == "__main__":
    main()