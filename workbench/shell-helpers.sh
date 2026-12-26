# Helpers for ~/.bashrc in WSL. Several scripts and their instructions use piip and pissh.

# the Pi's current address on the home network (WSL can't look up .local names, so Windows does it)
piip() { powershell.exe -NoProfile -Command "[System.Net.Dns]::GetHostAddresses('alexandria.local') | ? AddressFamily -eq 'InterNetwork' | select -First 1 -Expand IPAddressToString" | tr -d '\r'; }

# a shell or a command on the Pi. Change "pi" to your login there (ALX_PI_USER)
pissh() { ssh -t -o HostKeyAlias=alexandria pi@"$(piip)" "$@"; }
