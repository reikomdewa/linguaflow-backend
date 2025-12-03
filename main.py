import os
import json
import webvtt
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from yt_dlp import YoutubeDL
import glob

app = FastAPI()

class VideoRequest(BaseModel):
    url: str
    language: str  # e.g., 'fr', 'en', 'es'

@app.get("/")
def read_root():
    return {"status": "Service is running. Use POST /extract"}

def clean_text(text):
    # Remove newlines and extra spaces
    return " ".join(text.split())

@app.post("/extract")
def extract_video_data(request: VideoRequest):
    video_url = request.url
    target_lang = request.language
    
    # Configure yt-dlp to grab metadata and subtitles
    # We use a unique ID for the filename to avoid collisions
    temp_id = str(os.getpid()) 
    
    ydl_opts = {
        'quiet': True,
        'skip_download': True, # We only want metadata + subs, not video file
        'writesub': True,      # Write manual subtitles
        'writeautomaticsub': True, # Write auto-generated subtitles if manual not found
        'sublangs': [target_lang], # Target language
        'outtmpl': f'/tmp/{temp_id}_%(id)s', # Save to /tmp folder on linux/render
        # Use Android client to avoid some throttling issues
        'extractor_args': {'youtube': {'player_client': ['android', 'web']}},
    }

    try:
        with YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(video_url, download=True)
            
            # Prepare basic info
            video_title = info.get('title', 'Unknown Title')
            thumbnail = info.get('thumbnail', '')
            
            # yt-dlp saves subtitles to disk (e.g., /tmp/1234_VIDEOID.fr.vtt)
            # We need to find the file that was created
            search_pattern = f"/tmp/{temp_id}_*.vtt"
            files = glob.glob(search_pattern)
            
            transcript_lines = []
            
            if files:
                # Parse the VTT file
                vtt_file = files[0]
                for caption in webvtt.read(vtt_file):
                    transcript_lines.append({
                        "text": clean_text(caption.text),
                        "start": caption.start_in_seconds,
                        "end": caption.end_in_seconds
                    })
                
                # Cleanup: Delete the temp file
                os.remove(vtt_file)
            else:
                # No subtitles found in that language
                raise HTTPException(status_code=404, detail=f"No subtitles found for language '{target_lang}'")

            # Create full content block
            full_content = " ".join([t['text'] for t in transcript_lines])
            
            return {
                "title": video_title,
                "imageUrl": thumbnail,
                "videoUrl": video_url,
                "language": target_lang,
                "transcript": transcript_lines,
                "fullContent": full_content
            }

    except Exception as e:
        print(f"Error: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=10000)