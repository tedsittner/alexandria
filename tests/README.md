# Tests

Standard library only. From the repo root, in WSL:

    python3 -m unittest discover -s tests -v

Each test starts its own copy of a service on a spare port with a throwaway data folder under /tmp.
Nothing here touches the Pi, the staging drive or the real Mail and weather data.
