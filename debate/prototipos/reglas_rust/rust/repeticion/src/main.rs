use std::io::{BufRead, Write, stdin, stdout};
fn main() {
    let mut out = std::io::BufWriter::new(stdout().lock());
    for line in stdin().lock().lines() { writeln!(out, "{}", repeticion::replay(&line.unwrap())).unwrap(); }
}
