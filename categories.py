import re
from urllib.parse import urlsplit

from order_data import clean_url


CATEGORY_LABELS = {
    "web": "Сайты и веб-разработка",
    "design": "Дизайн и иллюстрации",
    "software": "Программирование, боты и ИИ",
    "marketing": "Маркетинг и реклама",
    "writing": "Тексты и переводы",
    "media": "Фото, видео и аудио",
    "business": "Бизнес и администрирование",
    "engineering": "Инженерия и архитектура",
    "education": "Обучение",
    "other": "Другое",
}

# Match the first topic in a source's category or title. More specific phrases
# come before broader patterns that start at the same position.
TOPICS = {
    "web": (
        r"(?:(?:веб)?дизайн|создание|разработка|в[её]рстка|редизайн)\s+сайт"
        r"|сайт|л[еэ]ндинг|интернет[\s-]+магазин|веб[\s-]*(?:приложен|разработ|дизайн)"
        r"|тильд|битрикс|(?:website|shopify|tilda|wordpress|webflow|opencart|html|css|e[\s-]?commerce)\b"
        r"|web[\s-]+(?:design|development|application|site)"
    ),
    "design": (
        r"дизайн|редизайн|логотип|нейминг|иллюстрац|брендинг|векторн|баннер"
        r"|(?:figma|photoshop|illustrat\w*|logo|branding|poster|graphic|packaging|vector|mockup)\b"
        r"|(?:book[\s-]+cover|ui[\s/-]*ux|3d[\s-]+(?:artist|model))|3d[\s-]*модел"
    ),
    "software": (
        r"программ|разработка\s+и\s+it\b|код\b|бот(?:ы|а|ов|ом)?\b|чат[\s-]*бот|автоматизац|нейросет|ии\b"
        r"|мобильн\w+\s+приложен|1с\b|(?:python|android|ios|vps|linux|api|sql|ai)\b"
        r"|(?:software|automation|chatbot|coding|programming|developer)\b"
        r"|(?:android|mobile|app|game)[\s-]+(?:app|development)"
    ),
    "marketing": (
        r"маркетинг|продвижен|реклам|таргет|лидогенерац|семантическ\w+\s+ядр|"
        r"рассылк|соцсет|сео\b|накрутк|"
        r"(?:seo|smm|ppc|marketing|advertising|ads)\b|social[\s-]+media|lead[\s-]+generation"
    ),
    "writing": (
        r"текст|копирайт|рерайт|сценарист|перевод|корректур|редактур|написание\s+стат"
        r"|(?:writing|copywriting|translation|proofreading|transcription|editing)\b|word[\s-]+processing"
    ),
    "media": (
        r"видео|фото|аудио|ролик|озвуч|монтаж|анимац|моуш[еэ]?н"
        r"|(?:video|videos|audio|photography|videography|animation|voiceover|storyboard)\b|after[\s-]+effects"
    ),
    "business": (
        r"бизнес|продаж|бухгалтер|консалтинг|администрирован|документ|обработк\w+\s+данн"
        r"|работа\s+с\s+клиент|(?:business|sales|accounting|bookkeeping|excel|spreadsheet)\b"
        r"|data[\s-]+(?:entry|management|extraction)"
    ),
    "engineering": (
        r"инженер|проектирован|архитектур|черт[её]ж|компас[\s-]*3d"
        r"|(?:engineering|architecture|autocad|archicad|solidworks|cad)\b"
    ),
    "education": r"обучен|преподавател|репетитор|наставнич|(?:tutor\w*|teaching|education)\b",
}

TOPIC_PATTERN = re.compile(
    "|".join(rf"(?P<{key}>(?<!\w)(?:{patterns}))" for key, patterns in TOPICS.items()),
    re.IGNORECASE,
)


def order_category(source: str, title: str, category: str | None, url: str) -> str:
    if source == "99designs":
        return "design"

    if source == "freelancer" and not category:
        # Existing cards can recover the same skill name from their project URL.
        path = urlsplit(clean_url(url) or "").path.strip("/").split("/")
        if len(path) >= 4 and path[0] == "projects":
            category = path[1].replace("-", " ")

    for candidate in (category, title):
        if candidate and (match := TOPIC_PATTERN.search(candidate)):
            return match.lastgroup
    return "other"
