The part of my configs and scripts which does not expose private information
about me is better left public, for two reasons. 
1. They can help others 
2. I can access them without logging to my github, in public working computers. 

# Principles
I manage my systems with several principles
1. Data-driven: system configurations are defined by descriptive data, instead
   of imperative scripts or programs.
2. Encapsulation: I try to enforce an abstract interface between data and the
   back-end which implements the effect of the configurations. 
3. Flexibility: although the state-of-the-art, functional & content-addressable
   pkg managers like Nix and Spack could do many things well, they have
weaknesses for certain situations. In particular, 
    - their models are designed for mature and stable packages, instead of one
      which undergoes heavy and rapid prototyping.
    - their models require additional information for each package, which still
      isn't available for many packages
    - they do not currently integrate well with other pkg managers, such as
      opam, npm.

# Architecture

## SaltStack for OS
The foundation of my system setup will be a core of stable packages and
configurations that comprise of the OS environment. I use Salt(Stack) for this
task. Salt's architecture reflects my principles 1 and 2 well; and it is
flexible enough to allow OS-specific configurations. In fact, flexibility
should be the most important part here, since I plan my configurations to be
cross-platform; and some OSes simply are not so compatible with a more powerful
yet more strict model of software. 

The primary job of the Salt files is to install the necessary packages, based
on a descriptive grains file the describes the roles and top-level settings of
the system. I also write an OOBE script to automate the generation of the
grains file (in ./scripts/oobe/). Accompanying this is to install configuration
files of software packages; many major packages allow descriptive and
cross-platform configuration files.

Where the OS gets more complex and needs some dedicated scripts to configure, I
will write my own scripts following my principles, and Salt only invokes them.
An example is ./srv/salt/desktop/files/configurator, which configures the
desktop environment of an OS, including shortcuts and display related settings.

## Functional, content-addressable managers for exact environment control
One reason why such managers were designed was to allow easy management of a
vast number of different configurations of software packages. In particular, in
scientific computing, one package of a fixed version may need to be compiled
many times with different compilers, flags, linking libraries, for different
targets, for experiments.

I use the Spack package manager for this task. It allows me to create
reproducible environments exact enough and manages them easily with its
content addressable design. Compared with similar works like Nix, I find the
biggest advantage of Spack it its not needing a specific system structure
(e.g., /var/nix), and can thus by installed without root permission and in
anywhere of a file system. In fact, it's unclear to me why Nix chose to enforce
this file system path. Spack also simplifies the description of packages
compared with Nix: whereas in Nix it's a full blown functional description
file, Spack's spec language is simple without loss of much exactness.

Salt will install Spack for me and set up fixed configurations for it.
Everything else I do inside spack is beyond Salt's control.

## Other pkg managers
As I stated earlier, Spack does not work well when it needs to manage packages
indirectly via other pkg managers (e.g. it's a mess to install opam in Spack
and try to install opam packages as Spack package as well). There are many
reasons for this problem, but the most impactful one is the custom structures
that package managers enforce on one's system (e.g. ~/.local ~/.config ~/.opam)
which Spack is unaware of.

As such, just like Salt doesn't know what's going on inside Spack, Spack
should also not have control for what's going on inside a package manager.
Moreover, at this stage, I am more inclined to use Salt to install package
managers. It will be a good contribution to the literature if one could figure
out how to unit them together, but for now let it be.
