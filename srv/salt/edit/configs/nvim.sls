# The nvim.sls installs neovim packages and configures nvim.

{% from "map.jinja" import user, home %}
{% from "map.jinja" import is_windows %}

include:
  - devel.git
{% if is_windows %}
  - windows
{% endif %}
  - edit.pkgs.nvim

{% if not is_windows %}

nvim_dir:
  file.recurse:
    - name: {{home}}/.config/nvim
    - require:
      - sls: edit.pkgs.nvim
    - source: salt://edit/files/nvim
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
      - sls: devel.git
{% endif %}
