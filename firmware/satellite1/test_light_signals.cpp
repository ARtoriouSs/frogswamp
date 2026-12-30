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
  CHECK(!signals.active() && signals.name().empty());
  signals.show("unknown", 0, 1000);
  CHECK(!signals.active());
  signals.show("red_blink", 0, 30000);
  signals.show("police", 1000, 5000);
  CHECK(signals.name() == "police");
  // asked again it lasts longer, but doesn't come in front
  signals.show("red_blink", 2000, 30000);
  CHECK(signals.name() == "police");
  CHECK(!signals.expire(5999) && signals.expire(6000));
  CHECK(signals.name() == "red_blink");
  CHECK(!signals.expire(31000) && signals.expire(32000) && !signals.active());
  signals.show("police", 0, 1000);
  signals.show("rainbow", 0, 1000);
  signals.stop("police");
  CHECK(signals.name() == "rainbow");
  signals.stop("");
  CHECK(!signals.active());
  // over the end of the 32-bit clock
  signals.show("police", 0xFFFFFF00u, 1000);
  CHECK(!signals.expire(0xFFFFFFFFu) && !signals.expire(500) && signals.expire(800));

  Signals drawing;
  const std::string picture = to_hex(frame("rainbow", 0).data());
  CHECK(picture.size() == 144 && drawing.drawing() == "none");
  CHECK(!drawing.set_drawing("ff0000") && !drawing.set_drawing(std::string(144, 'x')) && !drawing.active());
  CHECK(drawing.set_drawing(picture) && drawing.active() && drawing.name() == "drawing" && drawing.drawing() == picture);
  Rgb shown[LEDS];
  drawing.draw_now(123456, shown);
  CHECK(to_hex(shown) == picture);
  CHECK(!drawing.expire(0x7FFFFFFFu) && drawing.active());
  // any signal removes it, and it doesn't come back
  drawing.show("police", 0, 1000);
  CHECK(drawing.name() == "police" && drawing.drawing() == "none" && !drawing.set_drawing(picture));
  CHECK(drawing.expire(2000) && !drawing.active());
  CHECK(drawing.set_drawing(picture));
  drawing.clear_drawing();
  CHECK(!drawing.active());
  if (!failed) std::printf("light signals ok\n");
  return failed != 0;
}
