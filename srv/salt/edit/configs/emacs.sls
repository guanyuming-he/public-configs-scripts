# Installs emacs. No configuration is managed yet.

{% from 'map.jinja' import is_windows %}

include:
{% if is_windows %}
  - windows
{% endif %}
  - edit.pkgs.emacs
