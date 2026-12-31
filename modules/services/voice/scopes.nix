# What each speaker may do. These are rules for Claude plus blocked tools, not hard security:
# HA's generic tools (turn on, set position, read states) take a device name, so for those only the
# prompt rules guard. A script newly exposed in HA is open to guests until it is added to guest.deny
let
  ha = tool: "mcp__homeassistant__${tool}";
  food = map ha [
    "script__wellness_data"
    "script__food_log"
    "script__food_update"
    "script__food_delete"
    "script__food_recent"
  ];
in
{
  role_scopes = {
    owner = "admin";
    partner = "partner";
    # an unrecognised voice at the satellite while guest mode is off
    home = "home";
    guest = "guest";
  };
  scopes = {
    admin = {
      rules = [ ];
      deny = [ ];
    };
    partner = {
      rules = [
        "This speaker can't use food logging or the wellness and nutrition data (food, calories, sleep, steps, workouts, weight), not even about herself. If asked, say briefly that it isn't available to her"
      ];
      deny = food;
    };
    home = {
      rules = [
        "This is someone from the household at the voice satellite, voices aren't told apart. Don't use a name. Food logging and the wellness and nutrition data (food, calories, sleep, steps, workouts, weight) aren't available here: if asked, say briefly to use the phone or Telegram"
        "In voice jobs «я» can be the owner or the partner: when a person condition needs it, ask who is speaking. Leave asked_by out"
      ];
      deny = food;
    };
    guest = {
      rules = [
        "This speaker is a guest. In the home only these are allowed: guest mode (\"Guests\", and \"Guests sleep in\" for the room); the living room blinds; the TV and movie mode; the PS5 and game mode; reading any temperature or humidity sensor; air quality and the weather; Music Assistant and Spotify; YouTube; the movies and shows of the TV library; downloads through Seerr; the lights in the office, living room, hall, balcony and guest bathroom; floor warming and the towel heater in the guest bathroom; the coffee machine (drinks only, no cleaning); timers, alarms and reminders"
        "Never the master bathroom heaters, never the thermostat screen brightness, nothing else in the home. When GetLiveContext shows other devices, don't mention or change them"
        "No personal data about the household: wellness, food, location, the car, energy, maintenance, the calendar, to-do and shopping lists, other people's voice jobs, the messages in the inbox"
        "Timers and reminders only up to 24 hours from now: the time condition at most 1440 minutes ahead, expires_in_min at most 1440, actions only notify, announce, alarm, coffee or the allowed devices above, no person conditions. Jobs don't record who made them: list or cancel only the jobs made earlier in this conversation, and never read out other jobs"
        "When something isn't allowed, say briefly that it isn't available, in the speaker's language. Don't explain how to get around it"
      ];
      deny =
        food
        ++ map ha [
          "script__desk_up"
          "script__desk_down"
          "script__cube_event"
          "script__curtains_open"
          "script__curtains_close"
          "script__fridge_filter_reset"
          "script__car_part_reset"
          "script__maintenance_status"
          "script__coffee_rinse_milk"
          "script__coffee_calc_n_clean"
          "script__robot_clean_room"
          "script__robot_control"
          "script__robot_settings"
          "script__energy_history"
          "script__device_status"
          "script__car_status"
          "script__robot_status"
          "script__schedule_status"
          "script__history_lookup"
          "script__assistant_usage"
          "script__in_bed"
          "script__cleaning_done"
          "script__laundry_unloaded"
          "script__room_target_set"
          "script__room_boost"
          "script__room_boost_start"
          # it goes to the owner's Spotify account
          "script__like_song"
          "intent_script__FrogBalconyDoorOpen"
          "intent_script__FrogBalconyDoorClose"
          "intent_script__FrogBalconyToggle"
          "intent_script__FrogCurtainsOpen"
          "intent_script__FrogCurtainsClose"
          "intent_script__FrogInboxRead"
          "intent_script__FrogInboxLast"
          "intent_script__FrogInboxClear"
          "calendar__get_events"
          "todo__get_items"
          "intent__HassListAddItem"
          "intent__HassListCompleteItem"
          # every car tool
          "vag_connect__*"
        ];
    };
  };
}
