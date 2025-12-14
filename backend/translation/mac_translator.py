import argostranslate.package
import argostranslate.translate

class MacTranslator:
    def __init__(self):
        """Initialize and download required language models"""
        self._install_languages()
    
    def _install_languages(self):
        """Download translation models for en, hi, es, fr"""
        argostranslate.package.update_package_index()
        available_packages = argostranslate.package.get_available_packages()
        
        # Language pairs needed
        pairs = [
            ('en', 'hi'), ('hi', 'en'),
            ('en', 'es'), ('es', 'en'),
            ('en', 'fr'), ('fr', 'en'),
        ]
        
        for from_code, to_code in pairs:
            package = next(
                (p for p in available_packages 
                 if p.from_code == from_code and p.to_code == to_code),
                None
            )
            if package:
                argostranslate.package.install_from_path(package.download())
    
    def translate(self, text: str, source_lang: str, target_lang: str) -> str:
        """
        Translate text between languages
        
        Args:
            text: Text to translate
            source_lang: Source language code (en, hi, es, fr)
            target_lang: Target language code (en, hi, es, fr)
        
        Returns:
            Translated text
        """
        return argostranslate.translate.translate(text, source_lang, target_lang)


# Test it
if __name__ == "__main__":
    translator = MacTranslator()
    
    tests = [
        ("Hello, how are you?", "en", "hi"),
        ("Good morning", "en", "es"),
        ("Thank you", "en", "fr"),
    ]
    
    for text, src, tgt in tests:
        result = translator.translate(text, src, tgt)
        print(f"{src}->{tgt}: {text} → {result}")
