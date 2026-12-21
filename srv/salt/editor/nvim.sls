{% from 'map.jinja' import install_pkgs, is_windows, user %}

{% if is_windows %}
include:
  - windows
{% endif %}

{{ install_pkgs('edit_nvim_pkgs', 'edit_nvim', unless='su -l ' ~ user ~ ' -c \"command -v nvim >/dev/null 2>&1\"') }}
