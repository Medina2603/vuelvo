from django import template
from django.forms import CheckboxInput, CheckboxSelectMultiple, FileInput, RadioSelect

register = template.Library()


@register.inclusion_tag("partials/field.html")
def field(bound_field, **attrs):
    """Render a form field with label, help text and errors using the app's styles."""
    widget = bound_field.field.widget
    is_check = isinstance(widget, CheckboxInput)
    css = (
        "" if isinstance(widget, (CheckboxInput, RadioSelect, CheckboxSelectMultiple)) else "input"
    )
    if isinstance(widget, FileInput):
        css = (
            "block w-full text-sm file:mr-3 file:rounded-full file:border-0 "
            "file:bg-sand file:px-4 file:py-2 file:font-semibold"
        )
    if is_check:
        css = "h-5 w-5 rounded-md border-sand-dark text-brand focus:ring-brand"
    existing = widget.attrs.get("class", "")
    final_attrs = {"class": f"{css} {existing}".strip()}
    final_attrs.update({k.replace("_", "-"): v for k, v in attrs.items()})
    return {
        "f": bound_field,
        "widget": bound_field.as_widget(attrs=final_attrs),
        "is_check": is_check,
    }


@register.filter
def pluralize_es(value, forms="sello,sellos"):
    singular, plural = forms.split(",")
    try:
        return singular if int(value) == 1 else plural
    except (TypeError, ValueError):
        return plural


@register.filter
def icon_svg(name):
    """Inline SVG markup of a stamp icon by name (files in static/stamps/)."""
    from django.utils.safestring import mark_safe

    from apps.programs.views import stamp_svgs

    return mark_safe(stamp_svgs().get(str(name), ""))


@register.filter
def stamp_svg(program):
    return icon_svg(getattr(program, "stamp_icon", "star"))


@register.filter
def pattern_css(program, scale=1.0):
    from django.utils.safestring import mark_safe

    from apps.programs.patterns import css

    return mark_safe(css(program, float(scale)))


@register.filter
def pattern_opacity(program):
    from apps.programs.patterns import opacity

    return f"{opacity(program):.2f}"
