---
name: meshy-3d-print
description: Create 3D printable assets using Meshy AI. Converts reference images to 3D models with optional remeshing and retexturing. Use when the user wants to create 3D models, 3D print assets, generate STL/OBJ/GLB files, or convert images to 3D. Supports generating reference images with nano-banano-pro first.
allowed-tools: Read, Write, Edit, Bash, Glob, Grep, Agent
argument-hint: [image-path-or-description]
---

# Meshy 3D Print Asset Creator

Create 3D printable assets from reference images using Meshy AI API. Full workflow from reference image to print-ready 3D model.

## API Key

```
MESHY_API_KEY=msy_YOUR_MESHY_API_KEY
```

## Workflow Overview

```
[Reference Image] â†’ [Image to 3D] â†’ [Ask: Remesh?] â†’ [Ask: Retexture?] â†’ [Download Files]
       â†‘
 User provides OR
 generate with /nano-banano-pro
```

### Step-by-step:

1. **Get reference image** â€” user provides a path to an image, OR describe what they want and generate it using `/nano-banano-pro` skill first
2. **Image to 3D** â€” send image to Meshy API, poll until complete, download the 3D model
3. **Ask user: "Do you want to remesh?"** â€” if yes, remesh for print optimization (topology, polycount)
4. **Ask user: "Do you want to retexture/recolor?"** â€” if yes, retexture using the SAME reference image for color matching
5. **Download** â€” save all final files to output directory

## Output Directory

Save all files to `./3d-assets/` in the current working directory (create if needed). Name files based on a short description of the asset.

## Defaults (3D Print Optimized)

These are the defaults. User can override any of these by asking.

| Setting | Default | Why |
|---------|---------|-----|
| `ai_model` | `"latest"` | Best quality available |
| `topology` | `"triangle"` | Most compatible with slicers |
| `target_polycount` | `30000` | Good detail without being too heavy |
| `target_formats` | `["stl", "glb"]` | STL for printing, GLB for preview |
| `should_remesh` | `true` | Clean mesh for printing |
| `enable_pbr` | `false` | Not needed for most prints |
| `symmetry_mode` | `"auto"` | Let AI decide |

## API Integration

### Base URL & Auth

```
BASE_URL=https://api.meshy.ai/openapi/v1
AUTH_HEADER="Authorization: Bearer msy_YOUR_MESHY_API_KEY"
```

---

### Phase 1: Image to 3D

#### Create Task

If user provides a **single image**:

```bash
curl -s -X POST "https://api.meshy.ai/openapi/v1/image-to-3d" \
  -H "Authorization: Bearer msy_YOUR_MESHY_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "image_url": "<PUBLIC_URL_OR_BASE64_DATA_URI>",
    "ai_model": "latest",
    "topology": "triangle",
    "target_polycount": 30000,
    "should_remesh": true,
    "should_texture": true,
    "enable_pbr": false,
    "symmetry_mode": "auto",
    "target_formats": ["stl", "glb"]
  }'
```

If user provides **multiple images** (up to 4):

```bash
curl -s -X POST "https://api.meshy.ai/openapi/v1/multi-image-to-3d" \
  -H "Authorization: Bearer msy_YOUR_MESHY_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "image_urls": ["<URL_1>", "<URL_2>"],
    "ai_model": "latest",
    "topology": "triangle",
    "target_polycount": 30000,
    "should_remesh": true,
    "should_texture": true,
    "enable_pbr": false,
    "symmetry_mode": "auto",
    "target_formats": ["stl", "glb"]
  }'
```

**Response:** `{"result": "<TASK_ID>"}`

#### Converting Local Images to Base64 Data URI

When user provides a local file path, convert it to a base64 data URI:

```bash
# For PNG
BASE64=$(base64 -w 0 "/path/to/image.png")
IMAGE_URI="data:image/png;base64,${BASE64}"

# For JPG
BASE64=$(base64 -w 0 "/path/to/image.jpg")
IMAGE_URI="data:image/jpeg;base64,${BASE64}"
```

**IMPORTANT on Windows (Git Bash / MSYS):** Use `base64 -w 0` or `cat file | base64 -w 0` to encode without line breaks.

#### Poll for Completion

Poll every 10 seconds until `status` is `SUCCEEDED` or `FAILED`:

```bash
TASK_ID="<task-id-from-creation>"
ENDPOINT="image-to-3d"  # or "multi-image-to-3d"

while true; do
  RESULT=$(curl -s "https://api.meshy.ai/openapi/v1/${ENDPOINT}/${TASK_ID}" \
    -H "Authorization: Bearer msy_YOUR_MESHY_API_KEY")
  
  STATUS=$(echo "$RESULT" | python3 -c "import sys,json; print(json.load(sys.stdin)['status'])" 2>/dev/null || echo "$RESULT" | grep -o '"status":"[^"]*"' | head -1 | cut -d'"' -f4)
  PROGRESS=$(echo "$RESULT" | python3 -c "import sys,json; print(json.load(sys.stdin)['progress'])" 2>/dev/null || echo "?")
  
  echo "Status: ${STATUS} | Progress: ${PROGRESS}%"
  
  if [ "$STATUS" = "SUCCEEDED" ]; then
    echo "Task completed!"
    echo "$RESULT" > /tmp/meshy_task_result.json
    break
  elif [ "$STATUS" = "FAILED" ]; then
    echo "Task failed!"
    echo "$RESULT"
    break
  fi
  
  sleep 10
done
```

#### Download Model Files

After SUCCEEDED, extract URLs and download:

```bash
mkdir -p ./3d-assets

# Parse model URLs from the result
STL_URL=$(python3 -c "import json; d=json.load(open('/tmp/meshy_task_result.json')); print(d.get('model_urls',{}).get('stl',''))")
GLB_URL=$(python3 -c "import json; d=json.load(open('/tmp/meshy_task_result.json')); print(d.get('model_urls',{}).get('glb',''))")
THUMBNAIL_URL=$(python3 -c "import json; d=json.load(open('/tmp/meshy_task_result.json')); print(d.get('thumbnail_url',''))")

ASSET_NAME="<descriptive-name>"  # e.g., "dragon-figurine"

# Download files
[ -n "$STL_URL" ] && curl -sL "$STL_URL" -o "./3d-assets/${ASSET_NAME}.stl" && echo "Saved: ./3d-assets/${ASSET_NAME}.stl"
[ -n "$GLB_URL" ] && curl -sL "$GLB_URL" -o "./3d-assets/${ASSET_NAME}.glb" && echo "Saved: ./3d-assets/${ASSET_NAME}.glb"
[ -n "$THUMBNAIL_URL" ] && curl -sL "$THUMBNAIL_URL" -o "./3d-assets/${ASSET_NAME}-thumbnail.png" && echo "Saved: ./3d-assets/${ASSET_NAME}-thumbnail.png"
```

---

### Phase 2: Remesh (Optional â€” Ask User First)

**Ask the user:** "Do you want to remesh the model? This optimizes the mesh topology and polycount for 3D printing. You can also change the target polycount or topology (quad/triangle)."

Only proceed if user says yes.

#### Create Remesh Task

```bash
TASK_ID="<image-to-3d-task-id>"

curl -s -X POST "https://api.meshy.ai/openapi/v1/remesh" \
  -H "Authorization: Bearer msy_YOUR_MESHY_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "input_task_id": "'$TASK_ID'",
    "topology": "triangle",
    "target_polycount": 30000,
    "target_formats": ["stl", "glb"]
  }'
```

**Optional remesh parameters the user can customize:**
- `topology` â€” `"quad"` or `"triangle"` (default: triangle)
- `target_polycount` â€” 100 to 300,000 (default: 30,000)
- `target_formats` â€” any of: glb, fbx, obj, usdz, blend, stl
- `resize_height` â€” height in meters (for real-world scale)
- `auto_size` â€” let AI estimate the real-world size

#### Poll & Download (same pattern as Phase 1)

```bash
REMESH_TASK_ID="<remesh-task-id>"

while true; do
  RESULT=$(curl -s "https://api.meshy.ai/openapi/v1/remesh/${REMESH_TASK_ID}" \
    -H "Authorization: Bearer msy_YOUR_MESHY_API_KEY")
  
  STATUS=$(echo "$RESULT" | python3 -c "import sys,json; print(json.load(sys.stdin)['status'])" 2>/dev/null || echo "$RESULT" | grep -o '"status":"[^"]*"' | head -1 | cut -d'"' -f4)
  PROGRESS=$(echo "$RESULT" | python3 -c "import sys,json; print(json.load(sys.stdin)['progress'])" 2>/dev/null || echo "?")
  
  echo "Remesh Status: ${STATUS} | Progress: ${PROGRESS}%"
  
  if [ "$STATUS" = "SUCCEEDED" ]; then
    echo "$RESULT" > /tmp/meshy_remesh_result.json
    break
  elif [ "$STATUS" = "FAILED" ]; then
    echo "Remesh failed!"
    echo "$RESULT"
    break
  fi
  
  sleep 10
done

# Download remeshed files
STL_URL=$(python3 -c "import json; d=json.load(open('/tmp/meshy_remesh_result.json')); print(d.get('model_urls',{}).get('stl',''))")
GLB_URL=$(python3 -c "import json; d=json.load(open('/tmp/meshy_remesh_result.json')); print(d.get('model_urls',{}).get('glb',''))")

[ -n "$STL_URL" ] && curl -sL "$STL_URL" -o "./3d-assets/${ASSET_NAME}-remeshed.stl" && echo "Saved: ./3d-assets/${ASSET_NAME}-remeshed.stl"
[ -n "$GLB_URL" ] && curl -sL "$GLB_URL" -o "./3d-assets/${ASSET_NAME}-remeshed.glb" && echo "Saved: ./3d-assets/${ASSET_NAME}-remeshed.glb"
```

---

### Phase 3: Retexture (Optional â€” Ask User First)

**Ask the user:** "Do you want to retexture/recolor the model? I'll use the same reference image to match the original colors. You can also provide a text prompt for custom colors/style."

Only proceed if user says yes.

**IMPORTANT:** Use the SAME reference image from Phase 1 as `image_style_url` to preserve color accuracy. The user can also provide a `text_style_prompt` instead or in addition.

#### Create Retexture Task

```bash
# Use the image-to-3d task ID (or remesh task ID if remeshed)
SOURCE_TASK_ID="<task-id>"
REFERENCE_IMAGE="<same-image-url-or-base64-from-phase-1>"

curl -s -X POST "https://api.meshy.ai/openapi/v1/retexture" \
  -H "Authorization: Bearer msy_YOUR_MESHY_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "input_task_id": "'$SOURCE_TASK_ID'",
    "image_style_url": "'$REFERENCE_IMAGE'",
    "ai_model": "latest",
    "enable_original_uv": true,
    "enable_pbr": false,
    "target_formats": ["stl", "glb"]
  }'
```

**Optional retexture parameters the user can customize:**
- `text_style_prompt` â€” describe desired texture in words (max 600 chars)
- `image_style_url` â€” reference image for color/style (defaults to the original reference)
- `enable_pbr` â€” generate metallic/roughness/normal maps (default: false)
- `enable_original_uv` â€” preserve existing UV mapping (default: true)

#### Poll & Download (same pattern)

```bash
RETEX_TASK_ID="<retexture-task-id>"

while true; do
  RESULT=$(curl -s "https://api.meshy.ai/openapi/v1/retexture/${RETEX_TASK_ID}" \
    -H "Authorization: Bearer msy_YOUR_MESHY_API_KEY")
  
  STATUS=$(echo "$RESULT" | python3 -c "import sys,json; print(json.load(sys.stdin)['status'])" 2>/dev/null || echo "$RESULT" | grep -o '"status":"[^"]*"' | head -1 | cut -d'"' -f4)
  PROGRESS=$(echo "$RESULT" | python3 -c "import sys,json; print(json.load(sys.stdin)['progress'])" 2>/dev/null || echo "?")
  
  echo "Retexture Status: ${STATUS} | Progress: ${PROGRESS}%"
  
  if [ "$STATUS" = "SUCCEEDED" ]; then
    echo "$RESULT" > /tmp/meshy_retexture_result.json
    break
  elif [ "$STATUS" = "FAILED" ]; then
    echo "Retexture failed!"
    echo "$RESULT"
    break
  fi
  
  sleep 10
done

# Download retextured files
STL_URL=$(python3 -c "import json; d=json.load(open('/tmp/meshy_retexture_result.json')); print(d.get('model_urls',{}).get('stl',''))")
GLB_URL=$(python3 -c "import json; d=json.load(open('/tmp/meshy_retexture_result.json')); print(d.get('model_urls',{}).get('glb',''))")
THUMBNAIL_URL=$(python3 -c "import json; d=json.load(open('/tmp/meshy_retexture_result.json')); print(d.get('thumbnail_url',''))")

[ -n "$STL_URL" ] && curl -sL "$STL_URL" -o "./3d-assets/${ASSET_NAME}-retextured.stl" && echo "Saved: ./3d-assets/${ASSET_NAME}-retextured.stl"
[ -n "$GLB_URL" ] && curl -sL "$GLB_URL" -o "./3d-assets/${ASSET_NAME}-retextured.glb" && echo "Saved: ./3d-assets/${ASSET_NAME}-retextured.glb"
[ -n "$THUMBNAIL_URL" ] && curl -sL "$THUMBNAIL_URL" -o "./3d-assets/${ASSET_NAME}-retextured-thumbnail.png" && echo "Saved thumbnail"
```

---

## Error Handling

| Code | Meaning | Action |
|------|---------|--------|
| 400 | Bad request | Check image URL is accessible, params are valid |
| 401 | Auth failed | Check API key |
| 402 | No credits | Inform user they need to add credits at meshy.ai |
| 429 | Rate limited | Wait 30 seconds and retry |

## Generating Reference Images

If the user doesn't have a reference image, use the `/nano-banano-pro` skill to generate one first. Provide a detailed prompt describing the 3D object they want. Save the generated image, then use its path as input for Phase 1.

**Tips for good reference images for 3D:**
- Single object on a clean/white background
- Clear, well-lit, showing the full object
- Front-facing or 3/4 angle view
- No text overlays or watermarks
- For multi-image: provide front, side, back, and top views for best results

## Supported Formats Reference

| Format | Extension | Best For |
|--------|-----------|----------|
| STL | .stl | 3D printing (universal slicer support) |
| OBJ | .obj | 3D printing, modeling software |
| GLB | .glb | Web preview, AR/VR, digital use |
| FBX | .fbx | Game engines, animation software |
| USDZ | .usdz | Apple AR Quick Look |
| Blend | .blend | Blender (remesh only) |

## Quick Reference: All Endpoints

| Action | Method | Endpoint |
|--------|--------|----------|
| Create Image-to-3D | POST | `/openapi/v1/image-to-3d` |
| Create Multi-Image-to-3D | POST | `/openapi/v1/multi-image-to-3d` |
| Create Remesh | POST | `/openapi/v1/remesh` |
| Create Retexture | POST | `/openapi/v1/retexture` |
| Get task status | GET | `/openapi/v1/{type}/{id}` |
| Stream task | GET | `/openapi/v1/{type}/{id}/stream` |
| Delete task | DELETE | `/openapi/v1/{type}/{id}` |
| List tasks | GET | `/openapi/v1/{type}?page_num=1&page_size=10` |
