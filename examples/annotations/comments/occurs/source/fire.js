class FireOccurs {
  // @fire(>=2): FIRE_AT_LEAST
  atLeast() {
    emit("FIRE_AT_LEAST");
    emit("FIRE_AT_LEAST");
  }

  // @fire(1-2, info): /fire_range/i
  rangeRegex() {
    emit("FIRE_RANGE");
    emit("fire_range");
  }

  // @fire(<2): FIRE_BELOW
  below() {
    emit("FIRE_BELOW");
    emit("FIRE_BELOW");
  }

  // @fire(=0, info): FIRE_ZERO
  fireZero() {
    // FIRE_ZERO in a comment is excluded.
    emit("OTHER");
  }

  outside() {
    emit("FIRE_ZERO");
  }
}
