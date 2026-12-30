# PowerShell 7 profile (Windows only). Salt owns profile.ps1 and profile.d\.
# Personal settings belong in $PROFILE (Microsoft.PowerShell_profile.ps1),
# which loads afterwards. pwsh itself comes from the utility/shell_tools category.

{% from "map.jinja" import is_windows %}
{% from "tree/utility/shell_tools/map.jinja" import pwsh_dir %}

{% if is_windows %}
include:
  - install

pwsh_profile:
  file.managed:
    - require:
      - utility_shell_tools_pkgs
    - name: {{ (pwsh_dir ~ '\\profile.ps1') | json }}
    - source: salt://tree/utility/shell_tools/files/pwsh/profile.ps1
    - makedirs: True
    - backup: minion

pwsh_profile_dir:
  file.recurse:
    - require:
      - utility_shell_tools_pkgs
    - name: {{ (pwsh_dir ~ '\\profile.d') | json }}
    - source: salt://tree/utility/shell_tools/files/pwsh/profile.d
    - makedirs: True
    - clean: False
{% endif %}
