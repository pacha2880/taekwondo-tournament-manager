use serde_json::{Value, json};

pub fn error(kind: &str, loc: &[Value], msg: &str, input: &Value, ctx: Option<Value>) -> Value {
    let mut error = json!({"type": kind, "loc": loc, "msg": msg, "input": input});
    if let Some(ctx) = ctx { error["ctx"] = ctx; }
    error
}

#[derive(Clone, Copy)]
pub enum Whole { Fits(i64), Above, Below }

fn whole_text(text: &str) -> Option<Whole> {
    let text = text.trim();
    let (negative, digits) = match text.as_bytes().first()? { b'-' => (true, &text[1..]), b'+' => (false, &text[1..]), _ => (false, text) };
    let digits = digits.split_once('.').map_or(Some(digits), |(whole, zeros)| (!zeros.is_empty() && zeros.bytes().all(|b| b == b'0')).then_some(whole))?;
    if !digits.split('_').all(|part| !part.is_empty() && part.bytes().all(|b| b.is_ascii_digit())) { return None; }
    let number = digits.replace('_', "").parse::<i64>().map(|n| if negative { -n } else { n });
    Some(number.map_or(if negative { Whole::Below } else { Whole::Above }, Whole::Fits))
}

fn is_real(text: &str) -> bool { text.contains(['.', 'e', 'E']) }

pub fn whole_number(value: &Value) -> Result<Whole, &'static str> {
    match value {
        Value::Bool(yes) => Ok(Whole::Fits(*yes as i64)),
        Value::Number(number) => {
            let text = number.to_string();
            if !is_real(&text) { return whole_text(&text).ok_or("int_parsing"); }
            match number.as_f64() {
                Some(real) if !real.is_finite() => Err("finite_number"),
                Some(real) if real.fract() != 0.0 => Err("int_from_float"),
                Some(real) if real.abs() >= 9.2e18 => Err("int_parsing_size"),
                Some(real) => Ok(Whole::Fits(real as i64)),
                None => Err("finite_number"),
            }
        }
        Value::String(text) => whole_text(text).ok_or("int_parsing"),
        Value::Null | Value::Array(_) | Value::Object(_) => Err("int_type"),
    }
}

pub fn message_of(kind: &str) -> &'static str {
    match kind {
        "int_parsing_size" => "Unable to parse input string as an integer, exceeded maximum size",
        "finite_number" => "Tiene que ser un número",
        _ => "Tiene que ser un número entero",
    }
}

type Outside = Option<(&'static str, String, Value)>;

pub fn outside(schema: &Value, whole: Whole) -> Outside {
    let above = |max: i64| match whole { Whole::Above => true, Whole::Below => false, Whole::Fits(n) => n > max };
    let below = |min: i64| match whole { Whole::Above => false, Whole::Below => true, Whole::Fits(n) => n < min };
    let limit = |name: &str| schema[name].as_f64().map(|n| n as i64);
    match (limit("maximum"), limit("minimum")) {
        (Some(max), _) if above(max) => Some(("less_than_equal", format!("Tiene que ser {max} o menos"), json!({"le": max}))),
        (_, Some(min)) if below(min) => Some(("greater_than_equal", format!("Tiene que ser {min} o más"), json!({"ge": min}))),
        _ => None,
    }
}

pub fn real_number(value: &Value) -> Result<f64, &'static str> {
    match value {
        Value::Bool(yes) => Ok(*yes as i32 as f64),
        Value::Number(number) => number.as_f64().or_else(|| number.to_string().parse().ok()).ok_or("float_type"),
        Value::String(text) => {
            let text = text.trim();
            let separated = text.split('_').all(|part| !part.is_empty()) && !text.is_empty();
            text.replace('_', "").parse().ok().filter(|_| separated).ok_or("float_parsing")
        }
        Value::Null | Value::Array(_) | Value::Object(_) => Err("float_type"),
    }
}

fn shown(limit: f64) -> String { limit.to_string() }

pub fn outside_real(schema: &Value, real: f64) -> Outside {
    let limit = |name: &str| schema[name].as_f64();
    if let Some(max) = limit("maximum") && !(real <= max) { return Some(("less_than_equal", format!("Tiene que ser {} o menos", shown(max)), json!({"le": schema["maximum"]}))); }
    if let Some(min) = limit("minimum") && !(real >= min) { return Some(("greater_than_equal", format!("Tiene que ser {} o más", shown(min)), json!({"ge": schema["minimum"]}))); }
    if let Some(min) = limit("exclusiveMinimum") && !(real > min) { return Some(("greater_than", format!("Tiene que ser mayor que {}", shown(min)), json!({"gt": schema["exclusiveMinimum"]}))); }
    None
}

pub fn python_float(real: f64) -> String {
    if real != 0.0 && !(1e-4..1e16).contains(&real.abs()) && real.is_finite() {
        let (digits, power) = format!("{real:e}").split_once('e').map(|(d, p)| (d.to_owned(), p.parse::<i32>().unwrap())).unwrap();
        format!("{digits}e{}{:02}", if power < 0 { '-' } else { '+' }, power.abs())
    } else { format!("{real:?}") }
}

pub fn as_python_writes_it(value: &Value) -> Value {
    match value {
        Value::Number(number) if is_real(&number.to_string()) => serde_json::from_str(&python_float(number.as_f64().unwrap_or(f64::NAN))).unwrap_or(Value::Null),
        Value::Array(items) => items.iter().map(as_python_writes_it).collect(),
        Value::Object(fields) => fields.iter().map(|(k, v)| (k.clone(), as_python_writes_it(v))).collect(),
        other => other.clone(),
    }
}
