<p align="center">
  <img src="docs/images/banner.png" alt="observerX_ai" width="100%" />
</p>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white">
  <img alt="llama.cpp" src="https://img.shields.io/badge/llama.cpp-server-6d8bff">
  <img alt="Docker" src="https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white">
  <img alt="License" src="https://img.shields.io/badge/License-MIT-green">
</p>

# observerX_ai

A self-hosted, web-based platform for chatting with the
[**Qwen3.8-27B-Heretic-Abliterated-Uncensored-GGUF**](https://huggingface.co/0bserverx/Qwen3.8-27B-Heretic-Abliterated-Uncensored-GGUF)
model. Send **text**, **files**, **audio**, and **images** from a clean chat
interface. Everything runs locally with **Docker Compose**; no data leaves your machine.

<p align="center">
  <img src="docs/images/screenshot-welcome.png" alt="Welcome screen" width="90%" />
</p>

## Features

- 💬 **Text chat**: streaming responses, conversation memory, Markdown rendering.
- 🖼️ **Images**: passed natively to the model's vision projector.
- 🎤 **Audio**: transcribed with Whisper, then answered by the model.
- 📄 **Documents & code**: PDF, DOCX, TXT, CSV, JSON and source files are read
  and their contents fed to the model. Follow-up questions keep the file's content.
- 🐳 **One command**: `docker compose up` builds and starts everything.

## Screenshots

| Documents & code | Image understanding |
|---|---|
| ![Chat about a CSV file](docs/images/screenshot-document.png) | ![Describing a photo](docs/images/screenshot-image.png) |

## Architecture

![Architecture](docs/images/architecture.png)

| Service      | Role                                                             |
|--------------|------------------------------------------------------------------|
| `downloader` | Downloads the model weights + vision projector from Hugging Face |
| `llama`      | `llama.cpp` OpenAI-compatible inference server                   |
| `backend`    | FastAPI gateway: audio/document/image processing + streaming     |
| `web`        | nginx serving the chat UI and proxying the API                   |

## Requirements

- Docker + Docker Compose (v2).
- **Disk:** ~17 GB free for the default `Q4_K_M` weights (plus the ~0.6 GB projector).
- **RAM:** ~20 GB+ recommended to run the default quant on CPU. Pick a smaller
  quant in `.env` if you have less (see `MODEL_HF_FILE`).
- Internet access on first run (to download the model).

## Quick start

```bash
git clone https://github.com/<your-username>/observerX_ai.git
cd observerX_ai
cp .env.example .env      # adjust settings if you like
docker compose up --build
```

On Windows (PowerShell) use `copy .env.example .env` instead of `cp`.

The first run downloads ~17 GB, so it takes a while. When it's ready, open
**http://localhost:3000**. The status dot in the header turns **green** once the
model has finished loading.

### Running on an NVIDIA GPU

1. Install the [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html) on the host.
2. Set `LLAMA_NGL=99` in `.env`.
3. Start with the GPU override file:

   ```bash
   docker compose -f docker-compose.yml -f docker-compose.gpu.yml up --build
   ```

## Configuration

All settings live in `.env` (copied from [`.env.example`](.env.example)). Highlights:

| Variable             | Default           | Description                                             |
|----------------------|-------------------|---------------------------------------------------------|
| `MODEL_HF_FILE`      | `RVN-Q4_K_M.gguf` | Which quantization to download/run (smaller = lighter). |
| `ENABLE_VISION`      | `true`            | Download the projector and enable image understanding.  |
| `LLAMA_CTX`          | `16384`           | Context window in tokens.                               |
| `LLAMA_NGL`          | `0`               | GPU layers to offload. `0` = CPU only, `99` = full GPU. |
| `WHISPER_MODEL`      | `base`            | Speech-to-text model size (`tiny` … `large-v3`).        |
| `WHISPER_ENABLED`    | `true`            | Toggle audio transcription.                             |
| `DEFAULT_MAX_TOKENS` | `2048`            | Maximum length of a reply.                              |
| `MAX_DOC_CHARS`      | `24000`           | Extracted text kept per document.                       |
| `MAX_HISTORY_CHARS`  | `24000`           | Older chat history is dropped beyond this.              |
| `MAX_UPLOAD_MB`      | `50`              | Per-file upload limit.                                  |
| `WEB_PORT`           | `3000`            | Host port for the web UI.                               |

### Using a smaller model

```env
MODEL_HF_FILE=RVN-IQ3_M.gguf   # ~12.6 GB
```

Then run `docker compose up` again (only the new file is downloaded).

## How each input type is handled

- **Images** are EXIF-rotated, downscaled and sent to the model as image data,
  understood natively via the vision projector (`mmproj-*.gguf`).
- **Audio** is transcribed by Whisper inside the backend; the transcript is
  added to your message before it reaches the model.
- **Documents** (PDF/DOCX) and **text/code files** are parsed to plain text and
  included in your message (long files are truncated to fit the context window).
  Unsupported binary files are skipped with a note instead of sending garbage.

## Project structure

```
observerX_ai/
├── backend/                 # FastAPI gateway
│   ├── app/
│   │   ├── main.py          # API routes + SSE streaming
│   │   ├── config.py        # settings from environment variables
│   │   ├── llm.py           # llama.cpp client
│   │   └── processors/      # audio.py, document.py, image.py
│   ├── Dockerfile
│   └── requirements.txt
├── downloader/              # one-shot model downloader
├── llama/entrypoint.sh      # llama.cpp server launcher
├── frontend/                # index.html, app.js, styles.css
├── docs/images/             # README images
├── docker-compose.yml
├── docker-compose.gpu.yml   # NVIDIA GPU override
├── nginx.conf
└── .env.example
```

## Useful commands

```bash
docker compose up --build      # build + start
docker compose logs -f llama   # watch the model server (loading)
docker compose logs -f backend # watch the gateway
docker compose down            # stop
docker compose down -v         # stop and delete the downloaded model volume
```

## Troubleshooting

- **Status stays yellow / "model loading" for a long time:** a 27B model on CPU
  is slow to load and to generate. Check `docker compose logs -f llama`.
- **Out of memory:** switch `MODEL_HF_FILE` to a smaller quant, or lower `LLAMA_CTX`.
- **`/bin/sh^M: not found` on Windows:** the shell script got CRLF line endings.
  The repo's `.gitattributes` prevents this for fresh clones; otherwise convert
  `llama/entrypoint.sh` to LF.
- **Markdown not rendering:** the UI loads `marked`/`DOMPurify` from a CDN and
  falls back to plain text if you're offline; chat still works.

## Note

This project serves an **uncensored research model** with reduced safety
guardrails. Its output can be inaccurate, biased, or offensive. Use it
responsibly and in accordance with the model's Apache-2.0 license and applicable law.

## License

The code in this repository is released under the [MIT License](LICENSE).
The model weights are distributed separately under their own license.

---

Made by **Erik Hovhannisyan**
