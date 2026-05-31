Submission package contents

1. submission.csv
   Answer file. The format follows submission_example.csv exactly: id,ret.

2. api_interface_document.pdf
   RESTful API document for POST /chat, including JSON text input, Base64 image input, auth, response format, and readiness check.

3. technical_document.pdf
   Technical design document, including architecture, multimodal understanding, RAG retrieval, dialogue memory, and hallucination control.

4. validation_report.pdf
   Validation report, including test method, metrics, smoke test results, and stability notes.

5. source_code.zip
   Runnable source code package. It includes api, src, prompts, scripts, web source, requirements, README, and processed knowledge base files. It excludes virtual environments, node_modules, temporary logs, and model weights.

Run API example:
cd source_code
set KAFU_API_TOKEN=dev-token
set KAFU_STARTUP_WARMUP=blocking
set KAFU_CHAT_TIMEOUT_SECONDS=45
.\.venv39\Scripts\python.exe -m uvicorn api.main:app --host 0.0.0.0 --port 8000
