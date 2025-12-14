import ctranslate2
import transformers

class LocalTranslator:
    def __init__(self):
        # Use NLLB-200 model - supports 200+ languages including your 4
        model_name = "facebook/nllb-200-distilled-600M"
        
        # Download and convert model (one-time setup)
        self.tokenizer = transformers.AutoTokenizer.from_pretrained(model_name)
        
        # Load model for CPU inference
        # CTranslate2 uses optimized CPU kernels for M1
        self.translator = ctranslate2.Translator(model_name, device="cpu", compute_type="int8")
    
    def translate(self, text: str, source: str, target: str) -> str:
        """
        Args:
            text: Text to translate
            source: eng_Latn, hin_Deva, spa_Latn, fra_Latn
            target: eng_Latn, hin_Deva, spa_Latn, fra_Latn
        """
        source_lang = self._get_lang_code(source)
        target_lang = self._get_lang_code(target)
        
        input_tokens = self.tokenizer.convert_ids_to_tokens(
            self.tokenizer.encode(text)
        )
        
        results = self.translator.translate_batch(
            [input_tokens],
            target_prefix=[[target_lang]]
        )
        
        output_tokens = results[0].hypotheses[0]
        translation = self.tokenizer.decode(
            self.tokenizer.convert_tokens_to_ids(output_tokens)
        )
        
        return translation.strip()
    
    def _get_lang_code(self, lang: str) -> str:
        codes = {
            'en': 'eng_Latn',
            'hi': 'hin_Deva',
            'es': 'spa_Latn',
            'fr': 'fra_Latn'
        }
        return codes.get(lang, 'eng_Latn')


# Test
if __name__ == "__main__":
    t = LocalTranslator()
    result = t.translate("Hello world", "en", "hi")
    print(result)
