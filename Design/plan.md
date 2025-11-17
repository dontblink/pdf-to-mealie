# Product Requirements Document (PRD)

## Objective
Additional feature, which after uploading all images to mealie:
1. Sends each page image to a Vision Language Model (VLM) which returns a **bounding box** (`x`, `y`, `width`, `height`) for the food photograph within the image.
3. Crops each original image to the returned bounding box and uploads the cropped version via the **PUT** `/api/recipes/slug/image` endpoint.

## Scope
- **In‑scope**: VLM prompt design, response parsing, image cropping (Pillow), new API calls, error handling, logging, updates to `main.py`.
- **Out‑of‑scope**: Changing Mealie’s server‑side logic, supporting other image formats, UI changes.

## VLM Interaction
- Prompt must ask the model to output a JSON object with a single top‑level key:
  ```json
  {
    "bbox": { "x": int, "y": int, "width": int, "height": int }
  }
  ```
- We no longer need recipe detection

## Image Processing
- Use OpenCV to open the original PNG, crop using the bbox, and save as `<original>_cropped.png`.
- Cropping is performed **after** all original images have been uploaded to Mealie.
- If bbox parsing fails, fall back to the original image (the already‑uploaded original will remain).

## API Calls
1. **Upload Cropped Image**
   ```http
   PUT http://wintermute.local:9925/api/recipes/slug/image
   Content-Type: multipart/form-data
   -F image=@<cropped_image>.png;type=image/png
   -F extension=png
   ```

## Error Handling
- Log warnings when VLM does not return a valid bounding box.
- Continue processing remaining pages even if a single page fails.

## Non‑Functional Requirements
- **Performance**: Cropping < 200 ms per image.
- **Dependencies**: Add `opencv-python` (already in `requirements.txt`).
- **Logging**: INFO logs for bbox values, API responses; WARN for failures.

## Milestones
| Milestone | Description | Owner | Target |
|-----------|-------------|-------|--------|
| VLM Prompt & Parsing | Implement prompt, parse JSON & bbox | Dev | 2025‑12‑01 |
| Cropping Utility | Add Pillow‑based cropping function | Dev | 2025‑12‑03 |
| API Integration | Implement PUT calls | Dev | 2025‑12‑05 |
| Testing & Validation | End‑to‑end test with sample PDFs | QA | 2025‑12‑08 |
| Documentation | Update README & design doc | DevOps | 2025‑12‑10 |

## Open Questions
- Which VLM provider will be used (OpenAI, Anthropic, etc.)?
  - Defined through settings.json
- How to handle rotated images or non‑axis‑aligned food photos?
  - Don't handle for now

## Acceptance Criteria
- For each recipe page, the system stores a cropped food image in Mealie.
- All logs show successful bbox extraction and API responses.
- No unhandled exceptions; processing continues for all pages.
