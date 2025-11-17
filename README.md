# PDF‑to‑Mealie Converter

## Before all the AI generated stuff, disclaimers:
- this app is entirely vibe coded
- this app is pretty tailored towards my use case, but it should theoretically work with any multimodal enterprise or local models
- this app makes an additional call to the AI to get the bounding boxes for the food images, in addition to the call from mealie for the actual recipe/ingredients when you upload a photo. As a result:
  - if you're paying for an enterprise API, you'll double the amount of calls you're making (no idea how much it costs but just putting it out there)
  - if you're running a local model, you'll make two calls to your AI endpoint, which isn't insignificant. I'm using a Strix Halo, with Qwen3-VL-30B-A3B and it takes a few hours to upload an 84 page book. Expect to run this overnight unless your system is really fast.
Honestly, the best solution is to do a singular call in the mealie app itself, getting both the bounding box and the recipe in one go.

I've only tested this app on windows, but theoretically, should work on linux?

![script](doc_images/terminal.png)
![script](doc_images/recipes.png)


## What the app does

This command‑line tool extracts recipes from a PDF file and uploads them to a **Mealie** server.

1. **Convert PDF → images** – each page becomes a PNG.
2. **Upload original image** – the full page image is sent to Mealie to create a new recipe entry.
3. **Extract food‑photo bounding box** – a second LLM (VLM) returns a JSON bounding box for the food photograph.
4. **Crop & upload** – the image is cropped to the bounding box and the cropped picture is uploaded to the recipe.
5. **Organise** – a cookbook (named after the PDF) and a category are created (or reused) and all successfully uploaded recipes are bulk‑categorized.
- haven't figured out how to auto add the filter to the cookbook yet, so you'll need to add it manually for now
- dunno if there's a way to auto-parse the ingredients through the API

## Prerequisites

- Python 3.9+  
- `pip` (or `pipenv`/`poetry` if you prefer)  
- **OpenCV** (`cv2`) – required for image cropping (optional; the script will still run without it, but cropping will be disabled).  
- **pdf2image** – requires `poppler` installed on your system.  
- Access to a Mealie instance with an API key.  
- Access to an LLM endpoint that supports vision (e.g., OpenAI, Azure, etc.) and a separate VLM endpoint for bounding‑box extraction.

## Installation

```cmd
# Clone the repository (if you haven't already)
git clone <repo‑url>
cd <repo‑directory>

# Create a virtual environment (optional but recommended)
python -m venv venv
venv\Scripts\activate

# Install Python dependencies
pip install -r requirements.txt

# Install Poppler (Windows example)
# Download from: http://blog.alivate.com.au/poppler-windows/
# Then add the bin folder to your PATH, e.g.:
set PATH=%PATH%;C:\path\to\poppler\bin
```

## Configuration

Edit `settings.json` (or create it from the example) with the following keys:

```json
{
  "mealie_url": "https://your-mealie-instance.com",
  "mealie_api_key": "YOUR_MEALIE_API_KEY",
  "llm_endpoint": "https://your-llm-endpoint.com/v1/chat/completions",
  "llm_api_key": "YOUR_LLM_API_KEY",
  "llm_model": "gpt-4-vision-preview"
}
```

- `mealie_url` – base URL of your Mealie server.  
- `mealie_api_key` – API token for Mealie.  
- `llm_endpoint` – URL of the vision‑capable LLM.  
- `llm_api_key` – API token for the LLM.  
- `llm_model` – model name (e.g., `gpt-4-vision-preview`, `qwen3-vl`, etc.).

## Running the app

```cmd
python main.py --pdf path\to\your\recipes.pdf
```

The script will:

1. Convert the PDF to PNG images in an `images/` folder.  
2. Process each image, uploading it to Mealie and (if possible) cropping the food photograph.  
3. Create a cookbook and category named after the PDF file (without extension).  
4. Bulk‑categorize all successfully uploaded recipes.

## Troubleshooting

- **OpenCV not installed** – the script will still run, but cropping will be skipped. Install it with `pip install opencv-python`.
- **Poppler not found** – `pdf2image` will raise an error. Ensure Poppler’s `bin` directory is on your `PATH`.
- **LLM/VLM failures** – the script retries up to 3 times. Check your endpoint URLs and API keys if failures persist.
- **Mealie authentication errors** – verify the API key has the required permissions (create recipes, upload images, manage cookbooks/categories).

## License

This project is licensed under the MIT License. See the `LICENSE` file for details.
