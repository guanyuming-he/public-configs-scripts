# Installs Chocolatey, the package backend used on Windows (see map.jinja).
# Needs Salt 3007.1 or newer (chocolatey.bootstrapped) and an elevated shell.

{% from 'map.jinja' import is_windows %}

{% if is_windows %}
chocolatey_bootstrap:
  chocolatey.bootstrapped
{% endif %}
