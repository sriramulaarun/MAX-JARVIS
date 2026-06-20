/* ==========================================================================
   JARVIS MULTILINGUAL LANGUAGE CONTROLLER & DICTIONARY
   ========================================================================== */

const SUPPORTED_LANGUAGES = {
    'auto': { name: 'Auto Detect', code: 'auto', flag: '🌐', nativeName: 'Auto Detect' },
    'en-US': { name: 'English (US)', code: 'en-US', flag: '🇺🇸', nativeName: 'English (US)' },
    'en-GB': { name: 'English (UK)', code: 'en-GB', flag: '🇬🇧', nativeName: 'English (UK)' },
    'en-IN': { name: 'English (India)', code: 'en-IN', flag: '🇮🇳', nativeName: 'English (India)' },
    'te-IN': { name: 'Telugu', code: 'te-IN', flag: '🇮🇳', nativeName: 'తెలుగు' },
    'hi-IN': { name: 'Hindi', code: 'hi-IN', flag: '🇮🇳', nativeName: 'हिन्दी' },
    'ta-IN': { name: 'Tamil', code: 'ta-IN', flag: '🇮🇳', nativeName: 'தமிழ்' },
    'kn-IN': { name: 'Kannada', code: 'kn-IN', flag: '🇮🇳', nativeName: 'ಕನ್ನಡ' },
    'ml-IN': { name: 'Malayalam', code: 'ml-IN', flag: '🇮🇳', nativeName: 'മലയാളം' },
    'mr-IN': { name: 'Marathi', code: 'mr-IN', flag: '🇮🇳', nativeName: 'मराठी' },
    'bn-IN': { name: 'Bengali', code: 'bn-IN', flag: '🇮🇳', nativeName: 'বাংলা' },
    'ur-PK': { name: 'Urdu', code: 'ur-PK', flag: '🇵🇰', nativeName: 'اردو' },
    'pa-IN': { name: 'Punjabi', code: 'pa-IN', flag: '🇮🇳', nativeName: 'ਪੰਜਾਬੀ' },
    'gu-IN': { name: 'Gujarati', code: 'gu-IN', flag: '🇮🇳', nativeName: 'ગુજરાતી' },
    'es-ES': { name: 'Spanish (Spain)', code: 'es-ES', flag: '🇪🇸', nativeName: 'Español (España)' },
    'es-MX': { name: 'Spanish (Mexico)', code: 'es-MX', flag: '🇲🇽', nativeName: 'Español (México)' },
    'fr-FR': { name: 'French', code: 'fr-FR', flag: '🇫🇷', nativeName: 'Français' },
    'de-DE': { name: 'German', code: 'de-DE', flag: '🇩🇪', nativeName: 'Deutsch' },
    'ja-JP': { name: 'Japanese', code: 'ja-JP', flag: '🇯🇵', nativeName: '日本語' },
    'ko-KR': { name: 'Korean', code: 'ko-KR', flag: '🇰🇷', nativeName: '한국어' },
    'zh-CN': { name: 'Chinese (Simplified)', code: 'zh-CN', flag: '🇨🇳', nativeName: '简体中文' },
    'zh-TW': { name: 'Chinese (Traditional)', code: 'zh-TW', flag: '🇹🇼', nativeName: '繁體中文' },
    'ar-SA': { name: 'Arabic (Saudi)', code: 'ar-SA', flag: '🇸🇦', nativeName: 'العربية (السعودية)' },
    'ar-AE': { name: 'Arabic (UAE)', code: 'ar-AE', flag: '🇦🇪', nativeName: 'العربية (الإمارات)' },
    'pt-BR': { name: 'Portuguese (Brazil)', code: 'pt-BR', flag: '🇧🇷', nativeName: 'Português (Brasil)' },
    'pt-PT': { name: 'Portuguese (Portugal)', code: 'pt-PT', flag: '🇵🇹', nativeName: 'Português (Portugal)' },
    'it-IT': { name: 'Italian', code: 'it-IT', flag: '🇮🇹', nativeName: 'Italiano' },
    'ru-RU': { name: 'Russian', code: 'ru-RU', flag: '🇷🇺', nativeName: 'Русский' },
    'tr-TR': { name: 'Turkish', code: 'tr-TR', flag: '🇹🇷', nativeName: 'Türkçe' },
    'nl-NL': { name: 'Dutch', code: 'nl-NL', flag: '🇳🇱', nativeName: 'Nederlands' },
    'pl-PL': { name: 'Polish', code: 'pl-PL', flag: '🇵🇱', nativeName: 'Polski' },
    'sv-SE': { name: 'Swedish', code: 'sv-SE', flag: '🇸🇪', nativeName: 'Svenska' },
    'no-NO': { name: 'Norwegian', code: 'no-NO', flag: '🇳🇴', nativeName: 'Norsk' },
    'da-DK': { name: 'Danish', code: 'da-DK', flag: '🇩🇰', nativeName: 'Dansk' },
    'fi-FI': { name: 'Finnish', code: 'fi-FI', flag: '🇫🇮', nativeName: 'Suomi' },
    'cs-CZ': { name: 'Czech', code: 'cs-CZ', flag: '🇨🇿', nativeName: 'Čeština' },
    'el-GR': { name: 'Greek', code: 'el-GR', flag: '🇬🇷', nativeName: 'Ελληνικά' },
    'he-IL': { name: 'Hebrew', code: 'he-IL', flag: '🇮🇱', nativeName: 'עברית' },
    'id-ID': { name: 'Indonesian', code: 'id-ID', flag: '🇮🇩', nativeName: 'Bahasa Indonesia' },
    'ms-MY': { name: 'Malay', code: 'ms-MY', flag: '🇲🇾', nativeName: 'Bahasa Melayu' },
    'th-TH': { name: 'Thai', code: 'th-TH', flag: '🇹🇭', nativeName: 'ไทย' },
    'vi-VN': { name: 'Vietnamese', code: 'vi-VN', flag: '🇻🇳', nativeName: 'Tiếng Việt' },
    'uk-UA': { name: 'Ukrainian', code: 'uk-UA', flag: '🇺🇦', nativeName: 'Українська' },
    'hu-HU': { name: 'Hungarian', code: 'hu-HU', flag: '🇭🇺', nativeName: 'Magyar' },
    'ro-RO': { name: 'Romanian', code: 'ro-RO', flag: '🇷🇴', nativeName: 'Română' },
    'sk-SK': { name: 'Slovak', code: 'sk-SK', flag: '🇸🇰', nativeName: 'Slovenčina' },
    'hr-HR': { name: 'Croatian', code: 'hr-HR', flag: '🇭🇷', nativeName: 'Hrvatski' },
    'bg-BG': { name: 'Bulgarian', code: 'bg-BG', flag: '🇧🇬', nativeName: 'Български' },
    'lt-LT': { name: 'Lithuanian', code: 'lt-LT', flag: '🇱🇹', nativeName: 'Lietuvių' },
    'lv-LV': { name: 'Latvian', code: 'lv-LV', flag: '🇱🇻', nativeName: 'Latviešu' },
    'et-EE': { name: 'Estonian', code: 'et-EE', flag: '🇪🇪', nativeName: 'Eesti' },
    'sl-SI': { name: 'Slovenian', code: 'sl-SI', flag: '🇸🇮', nativeName: 'Slovenščina' },
    'fa-IR': { name: 'Persian', code: 'fa-IR', flag: '🇮🇷', nativeName: 'فارسی' },
    'ne-NP': { name: 'Nepali', code: 'ne-NP', flag: '🇳🇵', nativeName: 'नेपाली' },
    'si-LK': { name: 'Sinhala', code: 'si-LK', flag: '🇱🇰', nativeName: 'සිංහල' }
};

const LanguageManager = {
    storageKey: 'jarvis_language_pref',
    voiceGenderKey: 'jarvis_voice_gender',
    
    getSelectedLanguage() {
        return localStorage.getItem(this.storageKey) || 'auto';
    },
    
    setSelectedLanguage(langCode) {
        if (SUPPORTED_LANGUAGES[langCode]) {
            localStorage.setItem(this.storageKey, langCode);
            console.log(`[LanguageManager] Saved language preference: ${langCode}`);
        }
    },
    
    getVoiceGender() {
        return localStorage.getItem(this.voiceGenderKey) || 'female'; // Female by default matching Friday/JARVIS style
    },
    
    setVoiceGender(gender) {
        if (gender === 'male' || gender === 'female') {
            localStorage.setItem(this.voiceGenderKey, gender);
            console.log(`[LanguageManager] Saved voice gender: ${gender}`);
        }
    }
};
