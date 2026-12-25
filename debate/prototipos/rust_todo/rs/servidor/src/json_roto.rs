struct Reader<'a> { text: &'a [char], at: usize }
type Stop = (usize, &'static str);

pub fn where_python_stops(bytes: &[u8]) -> Stop {
    let text: Vec<char> = String::from_utf8_lossy(bytes).chars().collect();
    let mut reader = Reader { text: &text, at: 0 };
    reader.spaces();
    if let Err(stop) = reader.value() { return stop; }
    reader.spaces();
    (reader.at, "Extra data")
}

impl Reader<'_> {
    fn peek(&self) -> Option<char> { self.text.get(self.at).copied() }
    fn spaces(&mut self) { while matches!(self.peek(), Some(' ' | '\t' | '\n' | '\r')) { self.at += 1; } }

    fn value(&mut self) -> Result<(), Stop> {
        let rest = &self.text[self.at.min(self.text.len())..];
        for word in ["null", "true", "false", "NaN", "Infinity", "-Infinity"] {
            if rest.iter().take(word.len()).copied().eq(word.chars()) { self.at += word.len(); return Ok(()); }
        }
        match self.peek() {
            Some('"') => { self.at += 1; self.string() }
            Some('{') => { self.at += 1; self.object() }
            Some('[') => { self.at += 1; self.array() }
            Some('-' | '0'..='9') => self.number(),
            _ => Err((self.at, "Expecting value")),
        }
    }

    fn number(&mut self) -> Result<(), Stop> {
        let start = self.at;
        if self.peek() == Some('-') { self.at += 1; }
        match self.peek() {
            Some('0') => self.at += 1,
            Some('1'..='9') => self.digits(),
            _ => return Err((start, "Expecting value")),
        }
        if self.peek() == Some('.') && self.text.get(self.at + 1).is_some_and(char::is_ascii_digit) { self.at += 1; self.digits(); }
        if matches!(self.peek(), Some('e' | 'E')) {
            let sign = matches!(self.text.get(self.at + 1), Some('+' | '-')) as usize;
            if self.text.get(self.at + 1 + sign).is_some_and(char::is_ascii_digit) { self.at += 1 + sign; self.digits(); }
        }
        Ok(())
    }

    fn digits(&mut self) { while self.peek().is_some_and(|c| c.is_ascii_digit()) { self.at += 1; } }

    fn string(&mut self) -> Result<(), Stop> {
        let start = self.at - 1;
        loop {
            match self.peek() {
                None => return Err((start, "Unterminated string starting at")),
                Some('"') => { self.at += 1; return Ok(()); }
                Some('\\') => match self.text.get(self.at + 1) {
                    None => return Err((start, "Unterminated string starting at")),
                    Some('"' | '\\' | '/' | 'b' | 'f' | 'n' | 'r' | 't') => self.at += 2,
                    Some('u') if self.text.get(self.at + 2..self.at + 6).is_some_and(|h| h.iter().all(char::is_ascii_hexdigit)) => self.at += 6,
                    Some('u') => return Err((self.at + 1, "Invalid \\uXXXX escape")),
                    Some(_) => return Err((self.at, "Invalid \\escape")),
                },
                Some(c) if c < ' ' => return Err((self.at, "Invalid control character at")),
                Some(_) => self.at += 1,
            }
        }
    }

    fn object(&mut self) -> Result<(), Stop> {
        self.spaces();
        if self.peek() == Some('}') { self.at += 1; return Ok(()); }
        loop {
            if self.peek() != Some('"') { return Err((self.at, "Expecting property name enclosed in double quotes")); }
            self.at += 1;
            self.string()?;
            self.spaces();
            if self.peek() != Some(':') { return Err((self.at, "Expecting ':' delimiter")); }
            self.at += 1;
            self.spaces();
            self.value()?;
            self.spaces();
            match self.peek() {
                Some('}') => { self.at += 1; return Ok(()); }
                Some(',') => { self.at += 1; self.spaces(); }
                _ => return Err((self.at, "Expecting ',' delimiter")),
            }
        }
    }

    fn array(&mut self) -> Result<(), Stop> {
        self.spaces();
        if self.peek() == Some(']') { self.at += 1; return Ok(()); }
        loop {
            self.value()?;
            self.spaces();
            match self.peek() {
                Some(']') => { self.at += 1; return Ok(()); }
                Some(',') => { self.at += 1; self.spaces(); }
                _ => return Err((self.at, "Expecting ',' delimiter")),
            }
        }
    }
}
