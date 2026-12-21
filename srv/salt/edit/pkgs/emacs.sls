{% from 'map.jinja' import install_pkgs, is_windows %}

{% if is_windows %}
include:
  - windows
{% endif %}

{{ install_pkgs('edit_emacs_pkgs', 'edit_emacs') }}
