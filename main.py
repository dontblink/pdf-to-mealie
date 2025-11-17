import argparse
import json
import os
import sys
import base64
import requests
import time
try:
    import cv2
except ImportError:
    cv2 = None
    print("[WARN] OpenCV (cv2) not installed; image cropping will be disabled.")
from pdf2image import convert_from_path

# ---------- Configuration ----------
SETTINGS_PATH = os.path.join(os.path.dirname(__file__), 'settings.json')

def load_settings():
    with open(SETTINGS_PATH, 'r') as f:
        return json.load(f)

# ---------- PDF to Images ----------
def pdf_to_images(pdf_path, output_dir='images', dpi=150):
    os.makedirs(output_dir, exist_ok=True)
    pages = convert_from_path(pdf_path, dpi=dpi)
    image_paths = []
    for i, page in enumerate(pages, start=1):
        img_path = os.path.join(output_dir, f'page_{i:03d}.png')
        page.save(img_path, 'PNG')
        image_paths.append(img_path)
    return image_paths

# ---------- Vision model check ----------
def is_recipe_page(image_path, llm_endpoint, llm_api_key, model_name):
    """Return True if the LLM says the image contains a recipe.
    The model name is taken from settings (key ``llm_model``)."""
    with open(image_path, 'rb') as f:
        img_b64 = base64.b64encode(f.read()).decode('utf-8')
    payload = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": "You are a helpful assistant that determines whether an image contains a cooking recipe. Answer with ONLY 'YES' or 'NO'."},
            {"role": "user", "content": [{"type": "image_url", "image_url": {"url": f"data:image/png;base64,{img_b64}"}}]}
        ],
        "max_tokens": 5000
    }
    headers = {"Authorization": f"Bearer {llm_api_key}"}
    try:
        resp = requests.post(llm_endpoint, json=payload, headers=headers, timeout=300)
        resp.raise_for_status()
        answer = resp.json()['choices'][0]['message']['content'].strip().upper()
        return answer == 'YES'
    except Exception as e:
        print(f"[WARN] Vision check failed for {image_path}: {e}")
        return False

# ---------- Mealie upload ----------
def upload_image_to_mealie(image_path, settings):
    """Upload original recipe image and return the API response."""
    url = f"{settings['mealie_url'].rstrip('/')}/api/recipes/create/image"
    headers = {"Authorization": f"Bearer {settings['mealie_api_key']}"}
    with open(image_path, 'rb') as f:
        files = {"images": (os.path.basename(image_path), f, "image/png")}
        resp = requests.post(url, headers=headers, files=files)
    resp.raise_for_status()
    data = resp.json()
    if isinstance(data, dict):
        return data
    else:
        return {"id": data}


def get_bbox_from_vlm(image_path, settings, max_retries=3):
    """Send image to VLM and return a dict with keys x, y, width, height."""
    with open(image_path, "rb") as f:
        img_b64 = base64.b64encode(f.read()).decode("utf-8")

    # Stronger system prompt
    system_prompt = (
        "You are a helpful assistant that extracts the bounding box of the food photograph in the image."
        "Respond **with ONLY** a JSON object exactly matching: "
        "{\"bbox\": {\"x\": int, \"y\": int, \"width\": int, \"height\": int}}. "
        "Do NOT add any extra text, explanations, or markdown."
    )
    # Fallback prompt used on retry attempts if the model returns malformed output
    fallback_prompt = (
        "Please respond ONLY with a JSON object of the food photograph in the exact format: "
        "{\"bbox\": {\"x\": int, \"y\": int, \"width\": int, \"height\": int}}. "
        "Do not include any additional text, explanations, or markdown."
    )

    payload = {
        "model": settings["llm_model"],
        "temperature": 0,
        "max_tokens": 200,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": [{"type": "image_url",
                                          "image_url": {"url": f"data:image/png;base64,{img_b64}"}}]}
        ],
    }

    headers = {"Authorization": f"Bearer {settings['llm_api_key']}"}

    # Helper: scale bbox from 1000x1000 grid to original image size
    def _scale_bbox(bbox, orig_w, orig_h):
        """Scale a bbox reported on a 1000x1000 grid to the original dimensions."""
        scale_x = orig_w / 1000.0
        scale_y = orig_h / 1000.0
        return {
            "x": int(bbox["x"] * scale_x),
            "y": int(bbox["y"] * scale_y),
            "width": int(bbox["width"] * scale_x),
            "height": int(bbox["height"] * scale_y),
        }

    for attempt in range(1, max_retries + 1):
        # On retries after the first attempt, switch to the fallback prompt
        if attempt > 1:
            payload["messages"][0]["content"] = fallback_prompt
        try:
            resp = requests.post(settings["llm_endpoint"], json=payload,
                                 headers=headers, timeout=300)
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]

            # Try direct JSON parse first
            try:
                data = json.loads(content)
            except json.JSONDecodeError:
                # Fallback: try to extract a JSON‑like dict manually
                import re
                # Look for a JSON object; if that fails, pull out numbers in order
                match = re.search(r"\{.*\}", content, re.DOTALL)
                if match:
                    try:
                        data = json.loads(match.group())
                    except json.JSONDecodeError:
                        # Still malformed – fall through to manual extraction
                        data = None
                else:
                    data = None

                if not data:
                    # Manual extraction: expect something like x:10 y:20 w:300 h:400
                    nums = re.findall(r"[-+]?\d*\.?\d+", content)
                    if len(nums) >= 4:
                        data = {
                            "bbox": {
                                "x": int(float(nums[0])),
                                "y": int(float(nums[1])),
                                "width": int(float(nums[2])),
                                "height": int(float(nums[3]))
                            }
                        }
                    else:
                        raise ValueError("Unable to parse bbox from VLM response")

            bbox = data.get("bbox")
            # If the model is Qwen3-VL, its bbox is on a 1000x1000 grid.
            if bbox and settings.get("llm_model", "").lower().startswith("qwen3-vl"):
                # Determine original image dimensions
                img = cv2.imread(image_path)
                if img is not None:
                    h, w = img.shape[:2]
                    bbox = _scale_bbox(bbox, w, h)
            return bbox
        except Exception as e:
            print(f"[WARN] VLM bbox extraction attempt {attempt} failed for {image_path}: {e}")
            if attempt == max_retries:
                return None
            time.sleep(1)  # short back‑off before retry


def crop_image(original_path, bbox):
    """Crop the original image using OpenCV and save as <original>_cropped.png."""
    img = cv2.imread(original_path)
    if img is None:
        raise FileNotFoundError(f"Unable to read image {original_path}")
    x = int(bbox['x'])
    y = int(bbox['y'])
    w = int(bbox['width'])
    h = int(bbox['height'])
    cropped = img[y:y+h, x:x+w]
    base, ext = os.path.splitext(original_path)
    cropped_path = f"{base}_cropped.png"
    cv2.imwrite(cropped_path, cropped)
    return cropped_path


def upload_cropped_image(cropped_path, slug, settings):
    """Upload the cropped image via PUT to the recipe slug endpoint."""
    url = f"{settings['mealie_url'].rstrip('/')}/api/recipes/{slug}/image"
    headers = {"Authorization": f"Bearer {settings['mealie_api_key']}"}
    with open(cropped_path, 'rb') as f:
        files = {
            "image": (os.path.basename(cropped_path), f, "image/png"),
            "extension": (None, "png")
        }
        resp = requests.put(url, headers=headers, files=files)
    resp.raise_for_status()
    return resp.json()

def cookbook_exists(settings, cookbook_name):
    """Return True if a cookbook with the given name already exists in Mealie."""
    url = f"{settings['mealie_url'].rstrip('/')}/api/households/cookbooks"
    headers = {"Authorization": f"Bearer {settings['mealie_api_key']}"}
    try:
        resp = requests.get(url, headers=headers, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        # Mealie returns a list of cookbooks; each has a 'name' field
        for cb in data:
            if cb.get('name', '').lower() == cookbook_name.lower():
                return True
        return False
    except Exception as e:
        print(f"[WARN] Failed to check existing cookbooks: {e}")
        return False


def create_cookbook(settings, cookbook_name):
    """Create a new cookbook in Mealie using the provided name, unless it already exists."""
    if cookbook_exists(settings, cookbook_name):
        print(f"[INFO] Cookbook '{cookbook_name}' already exists; skipping creation.")
        # Retrieve the existing cookbook info to return a compatible dict
        url = f"{settings['mealie_url'].rstrip('/')}/api/households/cookbooks"
        headers = {"Authorization": f"Bearer {settings['mealie_api_key']}"}
        resp = requests.get(url, headers=headers, timeout=30)
        resp.raise_for_status()
        for cb in resp.json():
            if cb.get('name', '').lower() == cookbook_name.lower():
                return cb
        # Fallback – return minimal info
        return {"name": cookbook_name, "slug": cookbook_name.lower().replace(' ', '-')}
    # ---- creation path when cookbook does not exist ----
    url = f"{settings['mealie_url'].rstrip('/')}/api/households/cookbooks"
    headers = {"Authorization": f"Bearer {settings['mealie_api_key']}"}
    payload = {
        "name": cookbook_name,
        "description": "",
        "slug": cookbook_name.lower().replace(' ', '-'),
        "position": 1,
        "public": False,
        "queryFilterString": ""
    }
    resp = requests.post(url, headers=headers, json=payload)
    resp.raise_for_status()
    return resp.json()


def create_category(settings, category_name):
    """
    Create a new category in Mealie using the provided name.
    Returns the JSON response from the API.
    """
    url = f"{settings['mealie_url'].rstrip('/')}/api/organizers/categories"
    headers = {"Authorization": f"Bearer {settings['mealie_api_key']}"}
    payload = {"name": category_name}
    resp = requests.post(url, headers=headers, json=payload)
    resp.raise_for_status()
    return resp.json()


def bulk_categorize(settings, recipe_ids, category):
    """
    Perform a bulk categorization of the given recipe IDs into the provided category.
    """
    url = f"{settings['mealie_url'].rstrip('/')}/api/recipes/bulk-actions/categorize"
    headers = {"Authorization": f"Bearer {settings['mealie_api_key']}", "Content-Type": "application/json"}
    payload = {
        "recipes": recipe_ids,
        "categories": [
            {
                "name": category.get("name"),
                "id": category.get("id"),
                "groupId": category.get("groupId", ""),
                "slug": category.get("slug", "")
            }
        ]
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=300)
    resp.raise_for_status()
    return resp.json()

# ---------- Main workflow ----------
def main():
    parser = argparse.ArgumentParser(description='Process PDF recipes and upload to Mealie')
    parser.add_argument('--pdf', required=True, help='Path to the PDF file')
    args = parser.parse_args()

    settings = load_settings()
    print('[INFO] Converting PDF to images...')
    images = pdf_to_images(args.pdf)
    print(f'[INFO] Generated {len(images)} images')

    # Create a cookbook and a category based on the PDF filename
    pdf_basename = os.path.splitext(os.path.basename(args.pdf))[0]
    try:
        cookbook = create_cookbook(settings, pdf_basename)
        print(f"[INFO] Cookbook '{pdf_basename}' ready with ID: {cookbook.get('id')}")
    except Exception as e:
        print(f"[WARN] Failed to ensure cookbook '{pdf_basename}': {e}")

    try:
        category = create_category(settings, pdf_basename)
        print(f"[INFO] Created category '{pdf_basename}' with ID: {category.get('id')}")
    except Exception as e:
        print(f"[WARN] Failed to create category '{pdf_basename}': {e}")

    successful_recipes = []
    for img_path in images:
        print(f'[INFO] Uploading original image {img_path}...')
        try:
            result = upload_image_to_mealie(img_path, settings)
            recipe_id = result.get('id')
            slug = result.get('slug')
            print(f"[SUCCESS] Uploaded recipe ID: {recipe_id}")
            print("[INFO] Full response:", json.dumps(result, indent=2))

            # ---- VLM bbox extraction and cropping ----
            bbox = get_bbox_from_vlm(img_path, settings)
            if bbox:
                try:
                    cropped_path = crop_image(img_path, bbox)
                    print(f"[INFO] Cropped image saved to {cropped_path}")
                    if recipe_id:
                        upload_cropped_image(cropped_path, str(recipe_id), settings)
                        print(f"[SUCCESS] Uploaded cropped image for recipe ID '{recipe_id}'")
                except Exception as ce:
                    print(f"[WARN] Cropping/upload failed for {img_path}: {ce}")
            else:
                print(f"[WARN] No valid bbox for {img_path}; using original image only.")

            if recipe_id:
                successful_recipes.append(recipe_id)
        except Exception as e:
            print(f"[ERROR] Failed to process {img_path}: {e}")

    # Bulk categorize the successfully uploaded recipes
    if successful_recipes:
        try:
            bulk_categorize(settings, successful_recipes, category)
            print(f"[INFO] Bulk categorized {len(successful_recipes)} recipes into category '{pdf_basename}'.")
        except Exception as e:
            print(f"[WARN] Bulk categorization failed: {e}")

if __name__ == '__main__':
    main()
