# System-wide settings. Each applies only when its grain is set.

{% from 'map.jinja' import is_windows %}

{% set timezone = salt['grains.get']('system.timezone', '', delimiter='.') %}
{% set locale = salt['grains.get']('system.locale', '', delimiter='.') %}

{% if timezone or locale %}
include:
{% if timezone %}
  - system.timezone
{% endif %}
{% if locale %}
  - system.locale
{% endif %}
{% endif %}
