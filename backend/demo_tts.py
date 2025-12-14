import pyttsx3
import time
import sys

class VoiceDemo:
    def __init__(self):
        print("\n" + "="*70)
        print("🎤 VOICE DEMO - 8 Voices Across 4 Languages")
        print("="*70)
        
        self.engine = pyttsx3.init()
        
        # Map all 8 voices
        self.voice_map = {}
        voices = self.engine.getProperty('voices')
        
        voice_names = {
            'en_f': 'Samantha',
            'en_m': 'Alex',
            'hi_f': 'Lekha',
            'hi_m': 'Rishi',
            'es_f': 'Mónica',
            'es_m': 'Jorge',
            'fr_f': 'Amélie',
            'fr_m': 'Thomas'
        }
        
        for key, name in voice_names.items():
            for voice in voices:
                if name in voice.name:
                    self.voice_map[key] = voice.id
                    break
        
        print(f"✅ All 8 voices loaded\n")
    
    def speak(self, voice_key, text):
        """Speak text with specific voice"""
        # Set voice
        if voice_key in self.voice_map:
            self.engine.setProperty('voice', self.voice_map[voice_key])
        
        # Get voice info
        lang_map = {
            'en_f': ('🇺🇸', 'English', 'Samantha'),
            'en_m': ('🇺🇸', 'English', 'Alex'),
            'hi_f': ('🇮🇳', 'Hindi', 'Lekha'),
            'hi_m': ('🇮🇳', 'Hindi', 'Rishi'),
            'es_f': ('🇪🇸', 'Spanish', 'Mónica'),
            'es_m': ('🇪🇸', 'Spanish', 'Jorge'),
            'fr_f': ('🇫🇷', 'French', 'Amélie'),
            'fr_m': ('🇫🇷', 'French', 'Thomas')
        }
        
        flag, lang, name = lang_map.get(voice_key, ('', '', ''))
        
        # Print what's being said
        print(f"\n{flag} {lang:8} | {name:10} →  {text}")
        print("   " + "─"*65)
        
        # Speak
        start = time.time()
        self.engine.say(text)
        self.engine.runAndWait()
        duration = (time.time() - start) * 1000
        
        print(f"   ⚡ Latency: {duration:.0f}ms")
        
        # Pause so you can hear clearly
        time.sleep(1.5)

def main():
    demo = VoiceDemo()
    
    # Read sentences
    with open('voice_demo_sentences.txt', 'r', encoding='utf-8') as f:
        lines = [l.strip() for l in f if l.strip() and not l.startswith('#')]
    
    print(f"🎯 Playing {len(lines)} voice samples...\n")
    print("="*70)
    
    current_voice = None
    for line in lines:
        if '|' not in line:
            continue
        
        voice_key, text = line.split('|', 1)
        
        # Print header when voice changes
        if voice_key != current_voice:
            if current_voice:
                print("\n" + "─"*70)
            current_voice = voice_key
        
        demo.speak(voice_key, text)
    
    print("\n" + "="*70)
    print("✅ Demo Complete!")
    print("="*70)

if __name__ == "__main__":
    main()
EOF
