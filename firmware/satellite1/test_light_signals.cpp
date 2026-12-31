// g++ -std=c++20 test_light_signals.cpp && ./a.out. With "names" it prints the presets, with "frames" some frames of each
#include "light_signals.h"

#include <cstdio>
#include <set>

using namespace light_signals;

static int failed = 0;
#define CHECK(what) \
  if (!(what)) { \
    std::printf("line %d: %s\n", __LINE__, #what); \
    failed++; \
  }

static std::vector<Rgb> frame(const std::string &name, uint32_t ms) {
  std::vector<Rgb> leds(LEDS);
  draw(name, ms, leds.data());
  return leds;
}

static int lit(const std::vector<Rgb> &leds) {
  int count = 0;
  for (const auto &led : leds) count += !(led == BLACK);
  return count;
}

int main(int argc, char **argv) {
  if (argc > 1) {
    const bool frames = std::string(argv[1]) == "frames";
    for (const auto &name : NAMES) {
      if (!frames) std::printf("%s\n", name.c_str());
      for (uint32_t ms = 0; frames && ms < 5000; ms += 130) std::printf("%s %u %s\n", name.c_str(), ms, to_hex(frame(name, ms).data()).c_str());
    }
    return 0;
  }
  CHECK(std::set<std::string>(NAMES.begin(), NAMES.end()).size() == NAMES.size());
  for (const auto &name : NAMES) {
    int most = 0;
    for (uint32_t ms = 0; ms < 2000; ms += 20) most = std::max(most, lit(frame(name, ms)));
    if (most == 0) std::printf("%s shows nothing\n", name.c_str());
    CHECK(most > 0);
  }

  CHECK(frame("red_blink", 0) == std::vector<Rgb>(LEDS, RED));
  CHECK(lit(frame("red_blink", 200)) == 0);
  CHECK(frame("red_blink", 400) == std::vector<Rgb>(LEDS, RED));
  CHECK(frame("fridge_door", 0) == std::vector<Rgb>(LEDS, Rgb{0, 180, 255}));
  CHECK(frame("fridge_door", 500) == std::vector<Rgb>(LEDS, WHITE));
  const auto red = frame("police", 0), blue = frame("police", 480);
  CHECK(red[0] == RED && red[12] == BLACK && lit(red) == 12);
  CHECK(blue[0] == BLACK && blue[12] == BLUE && lit(blue) == 12);
  CHECK(lit(frame("police", 120)) == 0);
  CHECK(lit(frame("nothing_known", 0)) == 0);

  Signals signals;
  CHECK(signals.signal().empty());
  signals.show("unknown", 0, 1000);
  CHECK(signals.signal().empty());
  signals.show("red_blink", 0, 30000);
  signals.show("police", 1000, 5000);
  CHECK(signals.signal() == "police");
  // asked again it lasts longer, but doesn't come in front
  signals.show("red_blink", 2000, 30000);
  CHECK(signals.signal() == "police");
  CHECK(!signals.expire(5999) && signals.expire(6000));
  CHECK(signals.signal() == "red_blink");
  CHECK(!signals.expire(31000) && signals.expire(32000) && signals.signal().empty());
  signals.show("police", 0, 1000);
  signals.show("rainbow", 0, 1000);
  signals.stop("police");
  CHECK(signals.signal() == "rainbow");
  signals.stop("");
  CHECK(signals.signal().empty());
  // over the end of the 32-bit clock
  signals.show("police", 0xFFFFFF00u, 1000);
  CHECK(!signals.expire(0xFFFFFFFFu) && !signals.expire(500) && signals.expire(800));

  const auto look = [](Signals &on, uint32_t now) {
    std::vector<Rgb> leds(LEDS);
    on.draw_now(now, leds.data());
    return leds;
  };
  const auto pick = [](Signals &on, uint32_t now, Own own = Own::NONE, bool announcing = false, bool lamp = false) {
    return on.pick(now, own, announcing, lamp);
  };

  Signals drawing;
  const std::string picture = to_hex(frame("rainbow", 0).data());
  CHECK(picture.size() == 144 && drawing.drawing() == "none");
  CHECK(!drawing.set_drawing("ff0000", 0) && !drawing.set_drawing(std::string(144, 'x'), 0) && pick(drawing, 0).empty());
  CHECK(drawing.set_drawing(picture, 0) && pick(drawing, 0) == "drawing" && drawing.drawing() == picture);
  CHECK(to_hex(look(drawing, 123456).data()) == picture);
  CHECK(!drawing.changed(0x7FFFFFFFu) && pick(drawing, 0x7FFFFFFFu, Own::NONE, false, true) == "drawing");
  // any other light removes it, and it doesn't come back
  drawing.show("police", 0, 1000);
  CHECK(pick(drawing, 0) == "police" && drawing.drawing() == "none" && !drawing.set_drawing(picture, 0));
  CHECK(drawing.changed(2000) && pick(drawing, 2000).empty());
  drawing.set_drawing(picture, 0);
  CHECK(pick(drawing, 0, Own::OTHER).empty() && pick(drawing, 0).empty());
  drawing.set_drawing(picture, 0);
  CHECK(pick(drawing, 0, Own::NONE, true).empty() && pick(drawing, 0).empty());

  // tasks and messages take turns, each LED once
  std::set<int> places;
  for (int i = 0; i < WAITING_MOST; i++) places.insert({task_led(i), inbox_led(i)});
  CHECK(places.size() == LEDS && *places.begin() == 0 && *places.rbegin() == LEDS - 1);
  CHECK(task_led(0) == 0 && inbox_led(0) == 1 && task_led(1) == 2 && inbox_led(1) == 3 && inbox_led(11) == 23);

  const std::vector<int32_t> day{86400, 86400, 86400};
  Signals tasks;
  tasks.set_tasks(day, -1, false, 0);
  CHECK(pick(tasks, 0) == "tasks" && lit(look(tasks, 0)) == 3);
  CHECK(look(tasks, 0)[0] == YELLOW && look(tasks, 0)[1] == BLACK && look(tasks, 2000)[4] == YELLOW);
  tasks.set_tasks(std::vector<int32_t>(30, 86400), -1, false, 0);
  CHECK(lit(look(tasks, 0)) == WAITING_MOST && look(tasks, 0)[1] == BLACK);
  // breathes in the last hour only, and never goes fully dark
  tasks.set_tasks(std::vector<int32_t>{3700, 86400}, -1, false, 0);
  CHECK(look(tasks, 2000)[0] == YELLOW);
  CHECK(look(tasks, 202000)[0].r < 40 && look(tasks, 202000)[0].r > 0 && look(tasks, 204000)[0] == YELLOW);
  CHECK(look(tasks, 202000)[2] == YELLOW);
  // the device's lights, a signal, an announcement and HA's LED Ring hide them
  CHECK(pick(tasks, 0, Own::OTHER).empty() && pick(tasks, 0, Own::NONE, true).empty() && pick(tasks, 0, Own::NONE, false, true).empty());
  tasks.show("police", 0, 1000);
  CHECK(pick(tasks, 0) == "police" && tasks.changed(1000) && pick(tasks, 1000) == "tasks");
  // a drawing covers them until a new one comes
  CHECK(tasks.set_drawing(picture, 0) && pick(tasks, 0) == "drawing");
  tasks.set_tasks(std::vector<int32_t>{3700, 86400}, -1, false, 0);
  CHECK(pick(tasks, 0) == "drawing");
  tasks.set_tasks(day, -1, false, 0);
  CHECK(pick(tasks, 0) == "tasks");
  tasks.set_tasks(day, 30, true, 0);
  CHECK(pick(tasks, 0).empty());
  tasks.set_tasks(std::vector<int32_t>{}, -1, false, 0);
  CHECK(pick(tasks, 0).empty());

  Signals inbox;
  inbox.set_inbox(2);
  CHECK(pick(inbox, 0) == "inbox" && lit(look(inbox, 0)) == 2 && look(inbox, 0)[1] == GREEN && look(inbox, 2000)[3] == GREEN);
  inbox.set_tasks(day, -1, false, 0);
  CHECK(pick(inbox, 0) == "tasks and inbox" && lit(look(inbox, 0)) == 5 && look(inbox, 0)[0] == YELLOW && look(inbox, 0)[1] == GREEN);
  inbox.set_inbox(99);
  CHECK(lit(look(inbox, 0)) == 3 + WAITING_MOST);
  CHECK(pick(inbox, 0, Own::OTHER).empty() && pick(inbox, 0, Own::NONE, false, true).empty());
  // a new message removes a drawing, a read one doesn't
  CHECK(inbox.set_drawing(picture, 0));
  inbox.set_inbox(1);
  CHECK(pick(inbox, 0) == "drawing");
  inbox.set_inbox(2);
  CHECK(pick(inbox, 0) == "tasks and inbox");
  inbox.set_tasks(std::vector<int32_t>{}, -1, true, 0);
  CHECK(pick(inbox, 0).empty());
  inbox.set_tasks(std::vector<int32_t>{}, -1, false, 0);
  inbox.set_inbox(-1);
  CHECK(pick(inbox, 0).empty());

  // the last minute: full, half, empty, and the waiting tasks are back after it. Also over the end of the clock
  for (const uint32_t start : {0u, 0xFFFFF000u}) {
    Signals count;
    count.set_tasks(day, 100, false, start);
    CHECK(pick(count, start + 39000) == "tasks" && !count.changed(start + 39900) && count.changed(start + 40000));
    CHECK(count.set_drawing(picture, start) && pick(count, start + 40000) == "countdown" && count.drawing() == "none");
    CHECK(!count.set_drawing(picture, start + 40000));
    CHECK(look(count, start + 40000) == std::vector<Rgb>(LEDS, GREEN));
    CHECK(lit(look(count, start + 70000)) == 12 && look(count, start + 70000)[0] == GREEN);
    // told again, it doesn't jump
    count.set_tasks(day, 30.9f, false, start + 70000);
    CHECK(lit(look(count, start + 70000)) == 12);
    CHECK(lit(look(count, start + 100000)) == 0 && pick(count, start + 100000) == "countdown");
    CHECK(pick(count, start + 80000, Own::OTHER).empty());
    CHECK(pick(count, start + 101000) == "countdown" && count.changed(start + 101500) && pick(count, start + 101500) == "tasks");
  }
  // shorter than a minute it begins full too, cancelled it goes at once
  Signals quick;
  quick.set_tasks(std::vector<int32_t>{30}, 30, false, 0);
  CHECK(pick(quick, 0) == "countdown" && lit(look(quick, 0)) == LEDS && lit(look(quick, 15000)) == 12);
  quick.set_tasks(std::vector<int32_t>{}, -1, false, 5000);
  CHECK(quick.changed(5000) && pick(quick, 5000).empty());
  // a month ahead doesn't overflow
  quick.set_tasks(std::vector<int32_t>{2592000}, 2592000, false, 0);
  CHECK(pick(quick, 0) == "tasks" && look(quick, 2000)[0] == YELLOW);

  // the device's own timer: its own light until the last minute
  Signals timer;
  for (int second = 0; second <= 240; second++) timer.set_timer(300 - second, second * 1000);
  CHECK(pick(timer, 239000, Own::TIMER).empty() && pick(timer, 240000, Own::TIMER) == "timer countdown");
  CHECK(lit(look(timer, 270000)) == 12 && pick(timer, 270000, Own::OTHER).empty());
  timer.set_timer(0, 271000);
  CHECK(pick(timer, 271000, Own::TIMER).empty());
  if (!failed) std::printf("light signals ok\n");
  return failed != 0;
}
