"""Custom template filters for fraud detection app."""

from django import template

register = template.Library()


@register.filter
def dict_lookup(value, arg):
    """Lookup a key in a dictionary."""
    if isinstance(value, dict):
        return value.get(arg, '')
    return ''


@register.filter
def get_item(dictionary, key):
    """Get an item from a dictionary."""
    if isinstance(dictionary, dict):
        return dictionary.get(key)
    return None
