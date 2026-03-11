from django import template

register = template.Library()


@register.filter
def get_item(dictionary, key):
    try:
        return dictionary.get(key, "")
    except Exception:
        return ""


@register.filter
def format_amount(value):
    if value is None:
        return ""
    try:
        # Format with spaces for thousands and comma for decimal (Swedish style)
        s = f"{float(value):.2f}"
        parts = s.split(".")
        int_part = parts[0]
        dec_part = parts[1] if len(parts) > 1 else "00"
        # Add spaces every 3 digits from right
        int_part = "".join(
            reversed(
                [
                    c + (" " if i > 0 and i % 3 == 0 else "")
                    for i, c in enumerate(reversed(int_part))
                ]
            )
        )
        return f"{int_part},{dec_part}"
    except:
        return str(value)


@register.filter
def format_number(value):
    """Format a string as number if possible, else return as is."""
    if not value:
        return value
    try:
        num = float(value.replace(",", ".").replace(" ", ""))
        return format_amount(num)
    except:
        return value
