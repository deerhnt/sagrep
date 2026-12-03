emit("TOKEN");
const lowercase = "token";
// TOKEN in a comment is excluded from dynamic matches.
save("ready");

const fireCases = ["fire_range", "FIRE_EXACT", "FIRE_BELOW"];
const requireCases = ["REQUIRE_SHORT", "REQUIRE_LIMIT"];
const denyCases = ["DENY_LIMIT", "DENY_EXACT"];
