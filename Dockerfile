# Python 3.13.18 on Debian trixie (slim), pinned by digest. Dependabot
# proposes the new digest when the image changes.
FROM python:3.15.3-slim-trixie@sha256:b70a7fb3e60ceaf202ec9643be7d05cfddd334840ec58c54cda64242d743e41d

# The action uses only the standard library: nothing is installed.
# PYTHONSAFEPATH: the runner sets the working directory to the checkout
# of the calling repository; a json.py there must not shadow the
# standard library.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/action/src \
    PYTHONSAFEPATH=1

COPY src /action/src

# nobody: the action writes no files, it only reads the event and calls
# the two APIs.
USER 65534:65534

ENTRYPOINT ["python", "-m", "movidesk_mirror"]
