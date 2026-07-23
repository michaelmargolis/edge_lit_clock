MINUTES_UNITS = 0
MINUTES_TENS  = 10
HOURS_UNITS   = 20

# Hours tens LED mapping.
# PCB rev A has the outputs for digits 1 and 2 swapped:
#   logical digit 1 -> LED 31
#   logical digit 2 -> LED 30
HOURS_TENS_MAP = {1: 31, 2: 30,} # 1 and 2 are swapped on PCB for tens of hours 


def encode_time(timestr):
    try:
        hh, mm = timestr.split(":")

        if len(mm) != 2:
            raise ValueError("minutes must be two digits")

        out = []

        if len(hh) == 2:
            out.append(HOURS_TENS_MAP[int(hh[0])])
            out.append(HOURS_UNITS + int(hh[1]))
        else:
            out.append(HOURS_UNITS + int(hh))

        out.append(MINUTES_TENS + int(mm[0]))
        out.append(MINUTES_UNITS + int(mm[1]))

        return tuple(out)

    except (ValueError, IndexError, KeyError):
        raise ValueError(
            "invalid time format '{}', expected H:MM or HH:MM".format(timestr)
        )