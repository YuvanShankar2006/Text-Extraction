# TextExtract / EchoText

TextExtract is a small OCR web application for extracting text from scanned
images and PDF documents. It uses Tesseract OCR for text recognition and
provides an optional Groq-powered cleanup step that removes OCR noise while
preserving the original meaning.

The application includes:

- A responsive browser interface with drag-and-drop file upload
- PNG, JPG, JPEG, and PDF support
- A 10 MB maximum upload size
- Image previews for PNG and JPEG files
- Multi-page PDF OCR with page labels
- A copy-to-clipboard button
- Optional OCR post-processing through Groq
- Server-side upload validation, short-lived session cookies, and per-IP rate
  limiting

## Project structure

```text
TextExtraction/
|-- backend/
|   |-- main.py       # FastAPI application and API routes
|   `-- ocr.py        # Standalone command-line OCR utilities
|-- front end/
|   |-- index.html    # Web interface
|   |-- script.js     # Upload, API, preview, and clipboard behavior
|   `-- style.css     # Responsive application styles
|-- .env              # Local environment configuration
|-- requirements.txt  # Python dependencies
`-- README.md
```

## Requirements

- Windows
- Python 3.11
- Tesseract OCR installed locally
- A Groq API key for the optional "Remove Noise" feature

The OCR engine also requires the Tesseract language data to include English
(`eng`). PDFs are rendered at 2x scale before OCR.

## Installation

From the project root:

```powershell
py -3.11 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Install Tesseract OCR separately and note its executable path. The usual
Windows installation path is:

```text
C:\Program Files\Tesseract-OCR\tesseract.exe
```

Create or update the project `.env` file:

```dotenv
TESSERACT_CMD=C:/Program Files/Tesseract-OCR/tesseract.exe
GROQ_API_KEY=your_groq_api_key
ALLOWED_ORIGINS=
LOG_LEVEL=INFO
```

- `TESSERACT_CMD` explicitly points pytesseract to the Tesseract executable.
- `GROQ_API_KEY` is required only for the noise-cleanup endpoint.
- `ALLOWED_ORIGINS` is an optional comma-separated CORS allowlist.
- `LOG_LEVEL` controls Python application logging.

## Run the web application

Start the FastAPI server from the project root:

```powershell
.\venv\Scripts\Activate.ps1
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

Open <http://localhost:8000> in a browser.

FastAPI's static-file mount also serves the HTML, CSS, and JavaScript files
from the `front end` directory.

## Run OCR from the terminal

The standalone script accepts an image or PDF path and saves the result under
`output/`:

```powershell
python backend\ocr.py
```

Enter the source file path when prompted. The script:

- Applies grayscale conversion, Gaussian blur, and Otsu thresholding
- Uses Tesseract English OCR with PSM 6
- Adds page labels to extracted PDF text
- Creates the output file without overwriting an existing one

Example output location:

```text
output/document.txt
output/document_1.txt
```

## API

### `GET /`

Serves the web interface.

### `POST /extract`

Accepts a multipart form upload in the `file` field. Supported types are
`image/png`, `image/jpeg`, and `application/pdf`; the maximum size is 10 MB.
Requires the session cookie issued by `GET /`.

Example with `curl`:

```powershell
curl.exe -F "file=@C:\path\to\document.pdf" http://localhost:8000/extract
```

Example response:

```json
{
  "filename": "document.pdf",
  "extracted_text": "--- Page 1 ---\nExtracted text...",
  "message": "OCR completed successfully"
}
```

### `POST /llm`

Accepts extracted text as multipart form field `content` and asks Groq to
clean OCR artifacts. Requires the session cookie issued by `GET /`.

Example:

```powershell
curl.exe -F "content=This 1s noisy OCr text" http://localhost:8000/llm
```

Example response:

```json
{
  "deciphered_text": "This is noisy OCR text"
}
```

The Groq model is configured as `openai/gpt-oss-20b`.

## Supported files and limits

- `.png`
- `.jpg`
- `.jpeg`
- `.pdf`
- Maximum upload size: 10 MB

OCR accuracy depends on scan quality, resolution, contrast, fonts, orientation,
and image noise.

## Troubleshooting

### Tesseract is not found

Verify that Tesseract is installed and that `TESSERACT_CMD` points to
`tesseract.exe`. You can test the installation directly:

```powershell
& "C:\Program Files\Tesseract-OCR\tesseract.exe" --version
```

### Groq cleanup is unavailable

Set `GROQ_API_KEY` in `.env` or the process environment, then restart the
server.

### Uploads are rejected

The browser and server accept PNG, JPEG, and PDF files up to 10 MB. The server
checks the file signature as well as the declared MIME type; renaming a script
to `.png` does not make it an accepted image. The API also caps request bodies
before FastAPI parses them. Multipart framing is allowed up to an additional
64 KiB, while the actual uploaded file remains limited to 10 MB.

### A request is denied or rate limited

Load the app at `/` to receive its short-lived session cookie. The browser
sends this HttpOnly, SameSite=Strict cookie automatically with same-origin
requests to `/extract` and `/llm`. Cookies expire after 15 minutes; restarting
the server invalidates existing cookies. The homepage and these API endpoints
share a limit of 10 requests per IP address per minute. For production, serve
the app over HTTPS so the session cookie is marked Secure, and configure the
reverse proxy or gateway with a matching request-body limit.

### OCR does not recognize text

Try using a higher-resolution, properly rotated, and higher-contrast scan.
The current OCR pipeline expects predominantly clear English text.