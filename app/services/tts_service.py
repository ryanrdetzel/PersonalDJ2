import os
import hashlib
import openai
from pathlib import Path
from typing import Optional, Dict, Any
import time

class TTSService:
    """Service for generating DJ spot audio using OpenAI TTS"""

    def __init__(self, dj_spots_dir: str = None):
        # Default to parent directory structure
        if dj_spots_dir is None:
            base_path = Path(__file__).parent.parent.parent.parent  # Go up to PersonalDJ root
            dj_spots_dir = base_path / "dj_spots"

        self.dj_spots_dir = Path(dj_spots_dir)
        self.dj_spots_dir.mkdir(exist_ok=True)

        self.client = None
        self._initialize_openai()

    def _initialize_openai(self):
        """Initialize OpenAI client if API key is available"""
        try:
            from flask import current_app
            api_key = current_app.config.get('OPENAI_API_KEY')
        except RuntimeError:
            # Outside app context, try environment variable
            api_key = os.getenv('OPENAI_API_KEY')

        if api_key:
            self.client = openai.OpenAI(api_key=api_key)
        else:
            print("Warning: OPENAI_API_KEY not found. TTS features will be disabled.")

    def generate_dj_spot_audio(self, content: str, voice: str = "onyx",
                              speed: float = 1.0, cache: bool = True) -> Optional[str]:
        """
        Generate audio file for DJ spot content

        Args:
            content: The text content to convert to speech
            voice: OpenAI TTS voice (alloy, echo, fable, onyx, nova, shimmer)
            speed: Speech speed (0.25 to 4.0)
            cache: Whether to cache the generated audio

        Returns:
            Path to generated audio file, or None if generation failed
        """
        if not self.client:
            print("TTS service not available - no OpenAI API key")
            return None

        # Generate cache key based on content and voice settings
        cache_key = self._generate_cache_key(content, voice, speed)
        cached_file = self.dj_spots_dir / f"{cache_key}.mp3"

        # Return cached file if it exists
        if cache and cached_file.exists():
            print(f"Using cached TTS file: {cached_file}")
            return str(cached_file)

        try:
            print(f"Generating TTS audio for: '{content[:50]}...'")

            # Generate speech
            response = self.client.audio.speech.create(
                model="tts-1",  # or "tts-1-hd" for higher quality
                voice=voice,
                input=content,
                speed=speed
            )

            # Save to file
            output_file = cached_file if cache else self.dj_spots_dir / f"temp_{int(time.time())}.mp3"
            response.stream_to_file(output_file)

            print(f"TTS audio generated: {output_file}")
            return str(output_file)

        except Exception as e:
            print(f"Error generating TTS audio: {e}")
            return None

    def _generate_cache_key(self, content: str, voice: str, speed: float) -> str:
        """Generate a cache key for the TTS content"""
        # Create hash of content + settings
        content_hash = hashlib.md5(f"{content}_{voice}_{speed}".encode()).hexdigest()
        return f"dj_spot_{content_hash}"

    def get_voice_options(self) -> Dict[str, str]:
        """Get available TTS voice options"""
        return {
            "alloy": "Neutral, balanced voice",
            "echo": "Male voice, expressive",
            "fable": "Male voice, warm",
            "onyx": "Male voice, deep and authoritative (recommended for DJ)",
            "nova": "Female voice, energetic",
            "shimmer": "Female voice, soft and gentle"
        }

    def cleanup_old_files(self, max_age_days: int = 7):
        """Clean up old TTS files to save disk space"""
        try:
            current_time = time.time()
            max_age_seconds = max_age_days * 24 * 60 * 60

            deleted_count = 0
            for file_path in self.dj_spots_dir.glob("*.mp3"):
                if file_path.is_file():
                    file_age = current_time - file_path.stat().st_mtime
                    if file_age > max_age_seconds:
                        file_path.unlink()
                        deleted_count += 1

            if deleted_count > 0:
                print(f"Cleaned up {deleted_count} old TTS files")

        except Exception as e:
            print(f"Error during TTS cleanup: {e}")

    def get_file_info(self, file_path: str) -> Optional[Dict[str, Any]]:
        """Get information about a TTS file"""
        try:
            path = Path(file_path)
            if not path.exists():
                return None

            stat = path.stat()
            return {
                'file_path': str(path),
                'file_size': stat.st_size,
                'created_at': stat.st_ctime,
                'duration_estimate': stat.st_size / 32000,  # Rough estimate based on bitrate
                'exists': True
            }
        except Exception as e:
            print(f"Error getting file info: {e}")
            return None

    def test_tts_generation(self, test_content: str = None) -> Dict[str, Any]:
        """Test TTS generation with sample content"""
        if test_content is None:
            test_content = "Welcome to your PersonalDJ experience! This is a test of the text-to-speech system."

        result = {
            'tts_available': self.client is not None,
            'test_content': test_content,
            'voices_available': self.get_voice_options()
        }

        if self.client:
            # Try generating a short test file
            test_file = self.generate_dj_spot_audio(
                content=test_content,
                voice="onyx",
                speed=1.0,
                cache=False  # Don't cache test files
            )

            if test_file:
                file_info = self.get_file_info(test_file)
                result.update({
                    'test_successful': True,
                    'test_file': test_file,
                    'file_info': file_info
                })

                # Clean up test file
                try:
                    Path(test_file).unlink()
                except:
                    pass
            else:
                result['test_successful'] = False
                result['error'] = 'Failed to generate test audio'
        else:
            result['test_successful'] = False
            result['error'] = 'OpenAI client not available'

        return result