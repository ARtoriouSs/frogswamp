#pragma once
// The light signals HA can show on the Satellite1's ring (satellite1.yaml). Plain C++ without ESPHome, so
// test_light_signals.cpp runs on the PC. NAMES is also the preset list on HA's Notifications tab
// (www/notification-settings.js), and www/ring.js draws the same frames for its previews. A test compares both

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <string>
#include <vector>

namespace light_signals {

constexpr int LEDS = 24;

struct Rgb {
  uint8_t r, g, b;
  bool operator==(const Rgb &other) const { return r == other.r && g == other.g && b == other.b; }
};

constexpr Rgb BLACK{0, 0, 0};
constexpr Rgb RED{255, 0, 0};
constexpr Rgb BLUE{0, 40, 255};
constexpr Rgb WHITE{255, 255, 255};
constexpr Rgb YELLOW{255, 215, 0};
constexpr Rgb GREEN{0, 255, 40};

inline const std::vector<std::string> NAMES = {
    "red_blink",  "amber_blink", "green_blink", "blue_blink", "purple_blink", "white_blink", "red_pulse",   "amber_pulse",
    "green_pulse", "blue_pulse", "purple_pulse", "white_pulse", "red_spin",   "amber_spin",  "green_spin",  "blue_spin",
    "purple_spin", "white_spin", "police",       "water_leak",  "fridge_door", "sparkle",     "rainbow",
};

inline bool known(const std::string &name) { return std::find(NAMES.begin(), NAMES.end(), name) != NAMES.end(); }

inline Rgb scale(Rgb color, float by) {
  return {uint8_t(color.r * by), uint8_t(color.g * by), uint8_t(color.b * by)};
}

inline Rgb color_of(const std::string &name) {
  const std::string color = name.substr(0, name.find('_'));
  if (color == "red") return RED;
  if (color == "amber") return {255, 110, 0};
  if (color == "green") return GREEN;
  if (color == "blue") return BLUE;
  if (color == "purple") return {160, 0, 255};
  return WHITE;
}

inline Rgb rainbow(int step) {
  const int part = (step % 256 + 256) % 256;
  if (part < 85) return {uint8_t(255 - part * 3), uint8_t(part * 3), 0};
  if (part < 170) return {0, uint8_t(255 - (part - 85) * 3), uint8_t((part - 85) * 3)};
  return {uint8_t((part - 170) * 3), 0, uint8_t(255 - (part - 170) * 3)};
}

// One frame, `ms` after the signal began
inline void draw(const std::string &name, uint32_t ms, Rgb *leds) {
  const auto fill = [&](Rgb color) { std::fill(leds, leds + LEDS, color); };
  const auto ends_with = [&](const std::string &end) {
    return name.size() > end.size() && name.compare(name.size() - end.size(), end.size(), end) == 0;
  };
  fill(BLACK);
  if (ends_with("_blink")) {
    if (ms / 200 % 2 == 0) fill(color_of(name));
  } else if (ends_with("_pulse")) {
    const float wave = 0.5f - 0.5f * std::cos(ms % 2000 / 2000.0f * 6.2832f);
    fill(scale(color_of(name), 0.05f + 0.95f * wave));
  } else if (ends_with("_spin")) {
    // a comet with a tail of 10, once around in 1.2 s
    const int head = ms % 1200 * LEDS / 1200;
    for (int i = 0; i < 10; i++) {
      const float left = (10 - i) / 10.0f;
      leds[(head - i + LEDS) % LEDS] = scale(color_of(name), left * left);
    }
  } else if (name == "police") {
    // two flashes of red on one half, then two of blue on the other
    const uint32_t step = ms / 120 % 8;
    if (step == 0 || step == 2) std::fill(leds, leds + LEDS / 2, RED);
    if (step == 4 || step == 6) std::fill(leds + LEDS / 2, leds + LEDS, BLUE);
  } else if (name == "water_leak") {
    // this and the fridge door are as on the tree (modules/services/twinkly)
    fill(ms / 250 % 2 == 0 ? RED : BLUE);
  } else if (name == "fridge_door") {
    fill(ms / 500 % 2 == 0 ? Rgb{0, 180, 255} : WHITE);
  } else if (name == "sparkle") {
    const uint32_t step = ms / 100;
    for (int i = 0; i < LEDS; i++) {
      uint32_t noise = (step + 1) * 2654435761u ^ (i + 1) * 40503u;
      noise ^= noise >> 13;
      noise *= 1274126177u;
      if ((noise >> 16) % 6 == 0) leds[i] = {255, 220, 160};
    }
  } else if (name == "rainbow") {
    for (int i = 0; i < LEDS; i++) leds[i] = rainbow(i * 256 / LEDS + ms / 8);
  }
}

inline std::string to_hex(const Rgb *leds) {
  static const char DIGITS[] = "0123456789abcdef";
  std::string text;
  text.reserve(LEDS * 6);
  for (int i = 0; i < LEDS; i++) {
    for (const uint8_t part : {leds[i].r, leds[i].g, leds[i].b}) {
      text += DIGITS[part >> 4];
      text += DIGITS[part & 15];
    }
  }
  return text;
}

// False when it isn't RGB in hex for every LED
inline bool from_hex(const std::string &text, Rgb *leds) {
  if (text.size() != LEDS * 6) return false;
  uint8_t bytes[LEDS * 3];
  for (int i = 0; i < LEDS * 6; i++) {
    const char c = text[i];
    int digit;
    if (c >= '0' && c <= '9') digit = c - '0';
    else if (c >= 'a' && c <= 'f') digit = c - 'a' + 10;
    else if (c >= 'A' && c <= 'F') digit = c - 'A' + 10;
    else return false;
    bytes[i / 2] = i % 2 ? bytes[i / 2] | digit : digit << 4;
  }
  for (int i = 0; i < LEDS; i++) leds[i] = {bytes[i * 3], bytes[i * 3 + 1], bytes[i * 3 + 2]};
  return true;
}

// The last minute before something runs: the whole ring green, empty at the end. Less than a minute from the start on
// (a 30 s timer) begins with the whole ring too
class Countdown {
 public:
  // Told again and again, a second of difference doesn't move it
  void set(float seconds, uint32_t now) {
    if (!(seconds > 0)) {
      set_ = false;
      return;
    }
    const uint32_t left = std::min(seconds, MOST_SECONDS) * 1000;
    const uint32_t end = now + left;
    if (!set_ || std::abs(int32_t(end - end_)) > 2000) {
      end_ = end;
      length_ = std::min<uint32_t>(left, 60000);
    }
    set_ = true;
  }
  // A moment longer than the time, so the ring stays empty until what it waited for begins
  bool running(uint32_t now) const {
    const int32_t left = end_ - now;
    return set_ && left > -1500 && left <= int32_t(length_);
  }
  void draw(uint32_t now, Rgb *leds) const {
    const float lit = LEDS * std::max(0.0f, float(int32_t(end_ - now)) / length_);
    for (int i = 0; i < LEDS; i++) leds[i] = scale(GREEN, std::clamp(lit - i, 0.0f, 1.0f));
  }

 private:
  // HA tells the time again every hour, this only keeps it inside 32 bits
  static constexpr float MOST_SECONDS = 1000000;
  bool set_ = false;
  uint32_t end_ = 0, length_ = 1;
};

// The waiting tasks have every second LED, the messages of the inbox the ones between them
constexpr int WAITING_MOST = LEDS / 2;
inline int task_led(int task) { return task * 2; }
inline int inbox_led(int message) { return message * 2 + 1; }

// Which light of the device itself is on, see satellite1.yaml
enum class Own { NONE, TIMER, OTHER };

// What HA asked for. The newest signal shows, an older one that still runs comes back after it. Under them the countdown,
// the drawing, and the waiting tasks with the inbox. A drawing has no end, but any other light removes it for good
class Signals {
 public:
  void show(const std::string &name, uint32_t now, uint32_t duration) {
    if (!known(name)) return;
    for (auto &signal : signals_) {
      if (signal.name == name) {
        // asked again while it runs: only longer, it keeps its place and doesn't jump
        signal.end = now + duration;
        return;
      }
    }
    signals_.push_back({name, now, now + duration});
    drawn_ = false;
  }

  void stop(const std::string &name) {
    signals_.erase(std::remove_if(signals_.begin(), signals_.end(),
                                  [&](const Signal &signal) { return name.empty() || signal.name == name; }),
                   signals_.end());
  }

  // left: seconds until each waiting task runs or expires. next: seconds until the next one that runs at a set time, or -1.
  // quiet: neither the tasks nor a countdown show
  template<typename List> void set_tasks(const List &left, float next, bool quiet, uint32_t now) {
    const auto before = tasks_.size();
    tasks_.clear();
    for (const auto seconds : left) {
      if (tasks_.size() < WAITING_MOST) tasks_.push_back(seconds);
    }
    tasks_at_ = now;
    quiet_ = quiet;
    countdown_.set(next, now);
    if (tasks_.size() > before && !quiet) drawn_ = false;
  }

  // How many unread messages the inbox has
  void set_inbox(int messages) {
    const int before = inbox_;
    inbox_ = std::clamp(messages, 0, WAITING_MOST);
    if (inbox_ > before && !quiet_) drawn_ = false;
  }

  // The device's own timer, 0 when there is none
  void set_timer(float seconds, uint32_t now) { timer_.set(seconds, now); }

  // What shows now, empty for the device's own light. lamp: HA's LED Ring is on
  std::string pick(uint32_t now, Own own, bool announcing, bool lamp) {
    counting_ = countdown_.running(now);
    const bool counts = counting_ && !quiet_;
    if (own != Own::NONE || announcing || counts || !signals_.empty()) drawn_ = false;
    view_ = "";
    if (own == Own::TIMER && !quiet_ && timer_.running(now)) view_ = "timer countdown";
    else if (own != Own::NONE) view_ = "";
    else if (!signals_.empty()) view_ = signals_.back().name;
    else if (announcing) view_ = "";
    else if (counts) view_ = "countdown";
    else if (drawn_) view_ = "drawing";
    else if (quiet_ || lamp) view_ = "";
    else if (!tasks_.empty()) view_ = inbox_ > 0 ? "tasks and inbox" : "tasks";
    else if (inbox_ > 0) view_ = "inbox";
    return view_;
  }

  // True when something else may have to show: a signal ended, or a countdown began or ended
  bool changed(uint32_t now) { return expire(now) || countdown_.running(now) != counting_; }

  // True when a signal ended. Signed, as millis() starts again at 0 after 49 days
  bool expire(uint32_t now) {
    const auto before = signals_.size();
    signals_.erase(std::remove_if(signals_.begin(), signals_.end(),
                                  [&](const Signal &signal) { return int32_t(now - signal.end) >= 0; }),
                   signals_.end());
    return signals_.size() != before;
  }

  // Not while a signal or a countdown runs, that would remove it at once
  bool set_drawing(const std::string &pixels, uint32_t now) {
    if (!signals_.empty() || (countdown_.running(now) && !quiet_) || !from_hex(pixels, drawing_)) return false;
    drawn_ = true;
    return true;
  }
  void clear_drawing() { drawn_ = false; }
  std::string drawing() const { return drawn_ ? to_hex(drawing_) : "none"; }

  std::string signal() const { return signals_.empty() ? "" : signals_.back().name; }

  // What pick() chose
  void draw_now(uint32_t now, Rgb *leds) const {
    if (view_ == "timer countdown") timer_.draw(now, leds);
    else if (view_ == "countdown") countdown_.draw(now, leds);
    else if (view_ == "drawing") std::copy(drawing_, drawing_ + LEDS, leds);
    else if (view_ == "tasks" || view_ == "inbox" || view_ == "tasks and inbox") draw_waiting(now, leds);
    else draw(signal(), signals_.empty() ? 0 : now - signals_.back().start, leds);
  }

 private:
  // One yellow LED for a task, a green one for a message. In a task's last hour its LED breathes, once in 4 s
  void draw_waiting(uint32_t now, Rgb *leds) const {
    std::fill(leds, leds + LEDS, BLACK);
    const float breath = 0.1f + 0.9f * (0.5f + 0.5f * std::cos(now % 4000 / 4000.0f * 6.2832f));
    const int32_t passed = (now - tasks_at_) / 1000;
    for (size_t i = 0; i < tasks_.size(); i++) leds[task_led(i)] = scale(YELLOW, tasks_[i] - passed < 3600 ? breath : 1.0f);
    for (int i = 0; i < inbox_; i++) leds[inbox_led(i)] = GREEN;
  }

  struct Signal {
    std::string name;
    uint32_t start, end;
  };
  std::vector<Signal> signals_;
  Rgb drawing_[LEDS]{};
  bool drawn_ = false;
  std::vector<int32_t> tasks_;
  uint32_t tasks_at_ = 0;
  int inbox_ = 0;
  bool quiet_ = false;
  Countdown countdown_, timer_;
  bool counting_ = false;
  std::string view_;
};

// The device's own list. Not an ESPHome global: those are declared before this file is included
inline Signals &shown() {
  static Signals signals;
  return signals;
}

}  // namespace light_signals
