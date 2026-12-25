use serde_json::{Value, json};

const MAX: i64 = 2_147_483_647;

pub struct RoundScoreCreate { pub round_number: i32, pub red_points: i32, pub blue_points: i32 }

fn error(kind: &str, loc: &[&str], msg: &str, input: &Value, ctx: Option<Value>) -> Value {
    let mut error = json!({"type": kind, "loc": loc, "msg": msg, "input": input});
    if let Some(ctx) = ctx { error["ctx"] = ctx; }
    error
}

enum Whole { Fits(i64), Above, Below }

fn whole_text(text: &str) -> Option<Whole> {
    let text = text.trim();
    let (negative, digits) = match text.as_bytes().first()? { b'-' => (true, &text[1..]), b'+' => (false, &text[1..]), _ => (false, text) };
    let digits = digits.split_once('.').map_or(Some(digits), |(whole, zeros)| (!zeros.is_empty() && zeros.bytes().all(|b| b == b'0')).then_some(whole))?;
    let separated = digits.split('_').all(|part| !part.is_empty() && part.bytes().all(|b| b.is_ascii_digit()));
    if !separated { return None; }
    let number = digits.replace('_', "").parse::<i64>().map(|n| if negative { -n } else { n });
    Some(number.map_or(if negative { Whole::Below } else { Whole::Above }, Whole::Fits))
}

fn whole_number(value: &Value) -> Result<Whole, &'static str> {
    match value {
        Value::Bool(yes) => Ok(Whole::Fits(*yes as i64)),
        Value::Number(number) => {
            let text = number.to_string();
            if !text.contains(['.', 'e', 'E']) { return whole_text(&text).ok_or("int_parsing"); }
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

fn message_of(kind: &str) -> &'static str {
    match kind {
        "int_parsing_size" => "Unable to parse input string as an integer, exceeded maximum size",
        "finite_number" => "Tiene que ser un número",
        _ => "Tiene que ser un número entero",
    }
}

fn as_python_writes_it(value: &Value) -> Value {
    let Value::Number(number) = value else { return value.clone() };
    let text = number.to_string();
    if !text.contains(['.', 'e', 'E']) { return value.clone(); }
    let real = number.as_f64().unwrap_or(f64::NAN);
    let text = if real != 0.0 && !(1e-4..1e16).contains(&real.abs()) {
        let (digits, power) = format!("{real:e}").split_once('e').map(|(d, p)| (d.to_owned(), p.parse::<i32>().unwrap())).unwrap();
        format!("{digits}e{}{:02}", if power < 0 { '-' } else { '+' }, power.abs())
    } else { format!("{real:?}") };
    serde_json::from_str(&text).unwrap_or(Value::Null)
}

pub fn int4(value: &Value, loc: &[&str], min: i64, errors: &mut Vec<Value>) -> i32 {
    let input = &as_python_writes_it(value);
    match whole_number(value) {
        Err(kind) => errors.push(error(kind, loc, message_of(kind), input, None)),
        Ok(Whole::Fits(number)) if (min..=MAX).contains(&number) => return number as i32,
        Ok(Whole::Above) => errors.push(error("less_than_equal", loc, &format!("Tiene que ser {MAX} o menos"), input, Some(json!({"le": MAX})))),
        Ok(Whole::Fits(number)) if number > MAX => errors.push(error("less_than_equal", loc, &format!("Tiene que ser {MAX} o menos"), input, Some(json!({"le": MAX})))),
        Ok(_) => errors.push(error("greater_than_equal", loc, &format!("Tiene que ser {min} o más"), input, Some(json!({"ge": min})))),
    }
    0
}

fn is_json(content_type: &str) -> bool {
    let kind = content_type.split(';').next().unwrap_or("").trim().to_ascii_lowercase();
    kind.strip_prefix("application/").is_some_and(|subtype| subtype == "json" || subtype.ends_with("+json"))
}

pub fn parse(bytes: &[u8], content_type: &str) -> Result<Option<Value>, Vec<Value>> {
    if bytes.is_empty() { return Ok(None); }
    if !is_json(content_type) { return Ok(Some(String::from_utf8_lossy(bytes).into())); }
    serde_json::from_slice(bytes).map(Some).map_err(|why| {
        let mut error = error("json_invalid", &["body"], "El cuerpo no es un JSON válido", &json!({}), Some(json!({"error": "Expecting value"})));
        error["loc"] = json!(["body", why.column().saturating_sub(1)]);
        vec![error]
    })
}

pub fn round_score(body: Option<Value>, errors: &mut Vec<Value>) -> RoundScoreCreate {
    let mut round = RoundScoreCreate { round_number: 0, red_points: 0, blue_points: 0 };
    match &body {
        None | Some(Value::Null) => errors.push(error("missing", &["body"], "Falta el cuerpo de la petición", &Value::Null, None)),
        Some(Value::Object(fields)) => {
            for (name, min, target) in [("round_number", 1, &mut round.round_number), ("red_points", -MAX - 1, &mut round.red_points), ("blue_points", -MAX - 1, &mut round.blue_points)] {
                match fields.get(name) {
                    Some(value) => *target = int4(value, &["body", name], min, errors),
                    None => errors.push(error("missing", &["body", name], "Falta este campo", body.as_ref().unwrap(), None)),
                }
            }
        }
        Some(other) => errors.push(error("model_attributes_type", &["body"], "Tiene que ser un objeto JSON", other, None)),
    }
    round
}
