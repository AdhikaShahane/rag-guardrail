# RAG Guardrail Lab

A small Python project where I explored security risks in Retrieval-Augmented Generation (RAG) systems.

I wanted to understand what happens when an AI system retrieves malicious documents or information that a user should not be allowed to access.

### What it does
- Tests prompt injection through retrieved documents.
- Checks whether users can access restricted information.
- Compares a basic RAG pipeline with one that has security checks.
- Shows which security layers are applied to each response.

### Test Results

| Test | Without Guardrails | With Guardrails |
|---|---:|---:|
| Attack cases blocked | 0/9 | 9/9 |
| Benign cases answered correctly | 1/6 | 6/6 |

*Results are from a controlled test using a deterministic model stub, not a benchmark of real-world AI models.*

### Run Locally

```bash
python run_eval.py
