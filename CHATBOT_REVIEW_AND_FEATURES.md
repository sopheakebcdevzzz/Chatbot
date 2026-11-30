# RUPP AI Chatbot Review and Improvement Plan

## Review summary

The chatbot has a FastAPI backend, Ollama integration, FAISS retrieval, conversation history, streaming responses, and a React chat interface. This review identified risks around answer accuracy, retrieval quality, latency, input validation, error handling, and usability.

## Improvements implemented

- Constrain factual answers to retrieved context and instruct the assistant to abstain when no relevant source is found.
- Include source names in retrieved context and answers.
- Filter retrieval results by relevance and limit the number of documents provided to the model.
- Skip unnecessary query rewriting and use asynchronous model calls for follow-up rewrites.
- Avoid duplicating the current question in conversation history.
- Validate message and user ID lengths and provide clearer API errors.
- Encode streamed chunks as JSON so newlines and special characters survive streaming.
- Improve frontend HTTP/SSE error handling, preserve Markdown, and add mobile layout support.
- Add a health endpoint and configure low-temperature, bounded-length responses.

These changes reduce the risk of unsupported answers but cannot guarantee factual correctness if the source documents are inaccurate, incomplete, or outdated. Retrieval thresholds should be evaluated against representative RUPP questions.

## Remaining recommendations

### Answer accuracy

The final answer prompt does not clearly prevent the model from answering outside the retrieved context.

**Improvement**

- Use verified-context-only instructions.
- Say "I don't have verified information" when the context is insufficient.
- Recommend checking the official RUPP website or relevant RUPP office.
- Include the source document or FAQ for factual answers.
- Never invent admissions, tuition, scholarship, contact, schedule, program, or document requirements.

### Retrieval quality

The backend retrieves 10 documents without checking whether the documents are actually relevant.

**Improvement**

- Retrieve 4–6 documents.
- Add a relevance or similarity threshold.
- Add reranking after vector retrieval.
- Combine semantic search with exact question and keyword matching.
- Remove irrelevant or duplicate documents before sending context to the model.

### Conversation handling

The current message is included in chat history and then appended separately to the final prompt.

**Improvement**

- Pass only previous messages as conversation history.
- Pass the current question separately.
- Limit and summarize older history to control context size.
- Move conversation state to Redis or a database in production.

### Response speed

Every request performs an extra Ollama call to rewrite the query, even for independent or first questions.

**Improvement**

- Skip rewriting for the first question.
- Skip rewriting for clearly independent questions.
- Cache rewritten queries and repeated FAQ answers.
- Use exact FAQ lookup before retrieval and generation.
- Use a lower token limit and low sampling temperature.

### Input and API validation

The chat endpoint does not currently validate message length or empty values.

**Improvement**

- Reject empty messages.
- Limit messages to a reasonable character count.
- Limit the user ID length.
- Return clear JSON validation errors.
- Validate Ollama, FAISS, and Firebase availability through health checks.

### Error handling

The frontend does not check the HTTP status of chat requests. Backend failures may appear as generic chat failures.

**Improvement**

- Check `response.ok`.
- Display a clear backend error message.
- Add retry and stop/cancel controls.
- Avoid losing the previous successful conversation after an error.

### User interface

The frontend replaces whitespace with a single continuous line, which can remove Markdown formatting such as headings, paragraphs, and lists.

**Improvement**

- Preserve Markdown line breaks and formatting.
- Improve typing, source, and error indicators.
- Disable duplicate submissions while loading.
- Add keyboard focus and accessible labels.
- Make the chat responsive on mobile.

### Configuration and deployment

The frontend API URL and backend CORS origins are hard-coded for localhost.

**Improvement**

- Use environment variables for the API URL.
- Use environment variables for allowed frontend origins.
- Support development and production Ollama hosts.
- Add production and development configuration documentation.

## Recommended new features

### Accuracy features

- Show the source FAQ or document under factual answers.
- Add confidence labels:
  - Verified
  - Limited information
  - No verified information
- Add a "Report incorrect answer" action.
- Add a "Was this answer helpful?" rating.
- Add an unanswered-question queue for content improvement.
- Add official RUPP contact suggestions when verified information is unavailable.

### Speed features

- Return exact FAQ matches instantly from cache.
- Cache repeated questions and their approved answers.
- Cancel in-progress Ollama generation when the user sends a new request or closes the chat.
- Stream answer tokens immediately.
- Use hybrid retrieval before full LLM generation.

### User-friendly features

- Add suggested follow-up questions.
- Add a quick RUPP menu for admissions, faculties, fees, scholarships, and contacts.
- Add chat reset and conversation export actions.
- Preserve conversations after page refresh.
- Support Khmer and English answers with automatic language detection.
- Make suggested questions and response controls accessible by keyboard.

### Administration features

- Add an FAQ and source-document management dashboard.
- Review user feedback and low-confidence answers.
- Track unanswered questions.
- View retrieval and answer quality metrics.
- Rebuild the vector index through an authenticated administration API.

### Technical features

- Add a `/health` endpoint with Ollama and vector-index status.
- Add request IDs for chat traceability.
- Add structured application logs.
- Add per-user or per-session rate limiting.
- Use Server-Sent Events or an explicit JSON streaming event format.
- Separate event types for sources, answer chunks, completion, and errors.
- Run automated tests for retrieval, hallucination resistance, multilingual answers, and streaming.

## Recommended answer pipeline

1. Clean and validate the question.
2. Check exact-match FAQ cache.
3. Rewrite only dependent or ambiguous questions.
4. Search by semantic, exact-question, and keyword matching.
5. Rerank and remove weak or duplicate documents.
6. Require the model to answer only from verified context.
7. Stream the answer with source information.
8. Say that information is unavailable when evidence is weak.
9. Record feedback and unanswered questions for future content updates.

## Suggested implementation order

### Phase 1: Accuracy and reliability

- Add verified-context instructions.
- Add retrieval relevance thresholds.
- Add input validation.
- Add sources and abstention behavior.
- Improve HTTP and streaming errors.

### Phase 2: Speed

- Add exact FAQ matching.
- Skip unnecessary query rewrites.
- Add a repeated-question cache.
- Limit history and generated tokens.
- Add cancellation support.

### Phase 3: User experience

- Preserve Markdown formatting.
- Add follow-up questions.
- Add language support.
- Add feedback buttons.
- Add mobile and accessibility improvements.

### Phase 4: Administration

- Add feedback analytics.
- Add unanswered-question reports.
- Add content management.
- Add authenticated vector-index rebuilds.
- Add health and monitoring endpoints.
