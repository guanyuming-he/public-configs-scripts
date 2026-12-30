{% from 'map.jinja' import is_windows %}

{% if is_windows %}
# Applies the configurator on Windows. It writes the current account's registry
# and profile, so it only runs when Salt is run by main_user (elevated).

{% from 'map.jinja' import user, home, is_windows %}

include:
  - tree.desktop.configurator
  - install

{% if salt['environ.get']('USERNAME', '') | lower == user | lower %}
# jsonschema is required; pycaw is for the sound settings.
configurator_python_deps:
  cmd.run:
    - name: py -3 -m pip install jsonschema pycaw
    - unless: py -3 -c "import jsonschema, pycaw.pycaw"
    - require:
      - essential_pkgs

# windows.json next to common.json is merged in automatically.
setup_windows:
  cmd.run:
    - cwd: {{ (home ~ '\\.local\\opt') | json }}
    - name: >
        py -3 -m desktop-configurator apply --backend windows
        ./desktop-configurator/config/common.json
    - require:
      - cmd: configurator_python_deps
      - sls: tree.desktop.configurator
      - desktop_pkgs
{% else %}
desktop_windows_skipped:
  test.show_notification:
    - text: >-
        WARNING: desktop settings skipped: run Salt as main_user to apply them.
{% endif %}

{% endif %}
