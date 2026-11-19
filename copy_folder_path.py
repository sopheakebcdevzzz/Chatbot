import shutil

# Source FAISS index folder
source_folder = "./uni_index"

# Destination folder (change this to your target)
destination_folder = "./copy_vectorDB"

# Copy the entire directory
shutil.copytree(source_folder, destination_folder, dirs_exist_ok=True)

print(f"Copied FAISS DB from {source_folder} to {destination_folder}")