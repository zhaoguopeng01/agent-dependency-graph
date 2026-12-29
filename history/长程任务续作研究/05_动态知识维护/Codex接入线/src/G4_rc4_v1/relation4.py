import re
def units(s):
    # Preserve both occurrences and offsets; never use .find on repeated text.
    return [(m.start(),m.end(),m.group()) for m in re.finditer(r'[^。！？；\n]+[。！？；]?',s) if m.group().strip()]
