{% from "map.jinja" import user, home, install_pkgs %}
{% from "map.jinja" import os_fam, desktop, is_windows %}

{{ install_pkgs('bootstrap_pkgs', 'essential') }}

{# The shell and gpg states are not ported to Windows yet. #}
include:
{% if is_windows %}
  - windows.bootstrap
{% endif %}
  - edit
{% if not is_windows %}
  - shell
{% endif %}
  - utility
{% if not is_windows %}
  - gpg
{% endif %}
  - devel
{% if desktop != '' %}
  - desktop
{% endif %}
