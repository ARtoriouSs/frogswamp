{ pkgs, ... }:
pkgs.runCommand "test-voice-bridge-unit"
  {
    nativeBuildInputs = [
      (pkgs.python3.withPackages (ps: [
        ps.pytest
        ps.num2words
        ps.wyoming
      ]))
    ];
  }
  ''
    cp ${../modules/services/voice/bridge.py} bridge.py
    cp ${../modules/services/voice/test_bridge.py} test_bridge.py
    cp ${../modules/services/voice/web_guard.py} web_guard.py
    cp ${../modules/services/voice/test_web_guard.py} test_web_guard.py
    cp ${../modules/services/voice/report.py} report.py
    cp ${../modules/services/voice/test_report.py} test_report.py
    cp ${../modules/services/voice/usage.py} usage.py
    cp ${../modules/services/voice/test_usage.py} test_usage.py
    cp ${../modules/services/voice/sentences.py} sentences.py
    cp ${../modules/services/voice/test_sentences.py} test_sentences.py
    cp ${../modules/services/voice/test_stream.py} test_stream.py
    cp ${../modules/services/voice/warm.py} warm.py
    cp ${../modules/services/voice/test_warm.py} test_warm.py
    python -m pytest -q -p no:cacheprovider test_bridge.py test_web_guard.py test_report.py test_usage.py test_sentences.py test_stream.py test_warm.py
    # Silero's server and text prep, with a fake engine instead of the model
    cp ${../modules/services/voice/silero}/*.py .
    python -m pytest -q -p no:cacheprovider test_ru_text.py test_silero_wyoming.py
    # the voice sample recorder
    cp ${../modules/services/voice/recorder}/{recorder.py,test_recorder.py,phrases.json} .
    python -m pytest -q -p no:cacheprovider test_recorder.py
    touch $out
  ''
