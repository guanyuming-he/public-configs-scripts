# Installs emacs. No configuration is managed yet.

{% from 'map.jinja' import install_pkgs, is_windows %}

{% if is_windows %}
include:
  - windows.bootstrap
{% endif %}

{{ install_pkgs('emacs_pkgs', 'edit_emacs') }}
