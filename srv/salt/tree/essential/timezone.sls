# Uses timedatectl on Linux; Salt translates the IANA name on Windows.

{% set timezone = salt['grains.get']('system.timezone', '', delimiter='.') %}
{% if timezone %}
system_timezone:
  timezone.system:
    - name: {{ timezone | json }}
    # Leave the hardware clock alone, e.g. for a Windows dual boot.
    - utc: False
{% endif %}
