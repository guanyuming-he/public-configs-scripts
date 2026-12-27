# Uses timedatectl on Linux; Salt translates the IANA name on Windows.

system_timezone:
  timezone.system:
    - name: {{ salt['grains.get']('system.timezone', '', delimiter='.') | json }}
    # Leave the hardware clock alone, e.g. for a Windows dual boot.
    - utc: False
