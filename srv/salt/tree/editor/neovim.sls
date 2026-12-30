# The nvim.sls installs neovim packages and configures nvim.

{% from "map.jinja" import user, home %}
{% from "map.jinja" import is_windows %}

include:
  - tree.essential.git
  - install

{% if not is_windows %}

nvim_dir:
  file.recurse:
    - name: {{home}}/.config/nvim
    - require:
      - editor_pkgs
    - source: salt://tree/editor/files/nvim
    - user: {{user}}
    - group: {{user}}
    - dir_mode: 700
    - file_mode: 600
    - makedirs: True

nvim_lspconfig:
  git.latest:
    - name: https://github.com/neovim/nvim-lspconfig
    - target: {{home}}/.config/nvim/pack/nvim/start/nvim-lspconfig
    - user: {{user}}
    - require:
      - file: nvim_dir
      - sls: tree.essential.git
{% endif %}
