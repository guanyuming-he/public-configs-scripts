# PowerShell 7 profile (Windows only). Salt owns profile.ps1 and profile.d\.
# Personal settings belong in $PROFILE (Microsoft.PowerShell_profile.ps1),
# which loads afterwards. pwsh itself comes from `utility.pkgs: [shell]`.

{% from "map.jinja" import is_windows %}
{% from "shell/map.jinja" import pwsh_dir %}

{% if is_windows %}
pwsh_profile:
  file.managed:
    - require:
      - sls: utility.pkgs.shell
    - name: {{ (pwsh_dir ~ '\\profile.ps1') | json }}
    - source: salt://shell/files/pwsh/profile.ps1
    - makedirs: True
    - backup: minion

pwsh_profile_dir:
  file.recurse:
    - require:
      - sls: utility.pkgs.shell
    - name: {{ (pwsh_dir ~ '\\profile.d') | json }}
    - source: salt://shell/files/pwsh/profile.d
    - makedirs: True
    - clean: False
{% endif %}
