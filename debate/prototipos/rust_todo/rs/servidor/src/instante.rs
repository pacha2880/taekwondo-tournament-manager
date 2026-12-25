use chrono::NaiveDateTime;
use serde::{Serialize, Serializer};

pub struct Utc(pub NaiveDateTime);

impl Serialize for Utc {
    fn serialize<S: Serializer>(&self, serializer: S) -> Result<S::Ok, S::Error> {
        let whole_second = self.0.and_utc().timestamp_subsec_micros() == 0;
        serializer.collect_str(&self.0.format(if whole_second { "%Y-%m-%dT%H:%M:%SZ" } else { "%Y-%m-%dT%H:%M:%S%.6fZ" }))
    }
}
