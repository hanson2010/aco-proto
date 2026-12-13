"""Operations that an action can carry out in the simulation, with the one that undoes each of them."""

OPERATIONS = {"restore_setting": "apply_setting", "apply_setting": "restore_setting", "restart": None,
              "use_standby": "use_main", "use_main": "use_standby",
              "set_water_temperature": "set_water_temperature"}  # with its value: set_water_temperature=9
WRONG = ("no_effect", "not_completed")  # what a scenario can let go wrong
