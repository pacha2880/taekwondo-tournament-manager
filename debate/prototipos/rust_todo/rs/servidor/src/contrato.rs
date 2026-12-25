use std::sync::LazyLock;

use regex::Regex;
use serde_json::{Map, Value, json};
use strum::EnumMessage;
use speedate::{Date, DateTime, ParseError};

use crate::numeros::{self, Whole, as_python_writes_it, error, real_number, whole_number};

pub static TEXT: &str = include_str!("../../../openapi.json");
static DOCUMENT: LazyLock<Value> = LazyLock::new(|| serde_json::from_str(TEXT).unwrap());
pub static OPERATIONS: LazyLock<Vec<Operation>> = LazyLock::new(operations);

pub struct Operation { pub id: &'static str, method: String, path: Vec<&'static str>, parameters: &'static [Value], body: Option<Body> }
enum Body { Json(&'static Value), Form(&'static Value) }

pub enum Found { Operation(&'static Operation, Vec<String>), WrongMethod(String), Nothing }

fn operations() -> Vec<Operation> {
    let paths = DOCUMENT["paths"].as_object().unwrap();
    paths.iter().flat_map(|(path, methods)| methods.as_object().unwrap().iter().map(move |(method, operation)| {
        let content = &operation["requestBody"]["content"];
        Operation {
            id: operation["operationId"].as_str().unwrap(), method: method.to_uppercase(), path: path.split('/').collect(),
            parameters: operation["parameters"].as_array().map_or(&[], |p| p.as_slice()),
            body: content.get("application/json").map(|c| Body::Json(&c["schema"]))
                .or(content.get("application/x-www-form-urlencoded").map(|c| Body::Form(&c["schema"]))),
        }
    })).collect()
}

pub fn find(method: &str, path: &str) -> Found {
    let sent: Vec<&str> = path.split('/').collect();
    let matches = |o: &&Operation| o.path.len() == sent.len() && o.path.iter().zip(&sent).all(|(own, sent)| own.starts_with('{') && !sent.is_empty() || own == sent);
    let same_path: Vec<_> = OPERATIONS.iter().filter(matches).collect();
    match (same_path.iter().find(|o| o.method == method), same_path.first()) {
        (Some(operation), _) => {
            let values = operation.path.iter().zip(&sent).filter(|(own, _)| own.starts_with('{'));
            Found::Operation(operation, values.map(|(_, sent)| percent_encoding::percent_decode_str(sent).decode_utf8_lossy().into()).collect())
        }
        (None, Some(other)) => Found::WrongMethod(other.method.clone()),
        (None, None) => Found::Nothing,
    }
}

const NAMES_WITHOUT_BORDER_SPACES: &[&str] = &["ClubCreate", "ClubUpdate", "AthleteCreate", "AthleteUpdate", "TournamentCreate", "TournamentUpdate", "AreaCreate", "AreaUpdate", "ExhibitionBracketCreate"];
const SCORE_DECIMALS: Rule = Rule::Decimals(4, "El puntaje tiene que ser un número finito con 4 decimales como máximo");
const WEIGHT_DECIMALS: Rule = Rule::Decimals(1, "El peso tiene que ser un número finito con un decimal como máximo");

#[derive(Clone, Copy)]
enum Rule { NoRepeats(&'static str), Decimals(i32, &'static str), Ci, NotPoints }

fn rule_of(model: &str, field: &str) -> Option<Rule> {
    Some(match (model, field) {
        ("AreaQueueUpdate", "match_ids") => Rule::NoRepeats("Un combate no puede repetirse en la cola"),
        ("ExhibitionBracketCreate", "athlete_ids") => Rule::NoRepeats("Un atleta no puede repetirse en la llave"),
        ("TeamUserCreate" | "TeamUserUpdate", "roles") => Rule::NoRepeats("Un rol no puede repetirse"),
        ("PoomsaeScoreCreate" | "PoomsaeScoreCorrectionCreate", "score") | ("GradeGroupInput", "poomsae_min_gold" | "poomsae_min_silver" | "poomsae_min_bronze") => SCORE_DECIMALS,
        ("AthleteCreate" | "AthleteUpdate" | "WeighInCreate", "weight_kg") => WEIGHT_DECIMALS,
        ("AthleteCreate" | "AthleteUpdate", "ci") => Rule::Ci,
        ("ForfeitCreate", "win_method") => Rule::NotPoints,
        _ => return None,
    })
}

fn apply(rule: Rule, value: Value, sent: &Value, loc: &[Value], errors: &mut Vec<Value>) -> Value {
    static CI: LazyLock<Regex> = LazyLock::new(|| Regex::new("^[0-9]{5,9}(-[0-9A-Z]{2})?$").unwrap());
    let mut reject = |message: &str| errors.push(error("value_error", loc, message, sent, Some(json!({"error": {}}))));
    match (rule, &value) {
        (_, Value::Null) => {}
        (Rule::NoRepeats(message), Value::Array(items)) => if (1..items.len()).any(|i| items[..i].contains(&items[i])) { reject(message) },
        (Rule::Decimals(places, message), number) => {
            let real = number.as_f64().unwrap_or(f64::NAN);
            if !real.is_finite() || format!("{real:.*}", places as usize).parse::<f64>() != Ok(real) { reject(message) }
        }
        (Rule::Ci, Value::String(text)) => {
            let text = text.trim().to_uppercase();
            if text.is_empty() { return Value::Null; }
            if !CI.is_match(&text) { reject("El CI debe tener de 5 a 9 dígitos y, si corresponde, un complemento (ej. 1234567-1A)"); }
            return text.into();
        }
        (Rule::NotPoints, Value::String(method)) => if method == "points" { reject("Un retiro o una descalificación no es una victoria por puntos") },
        _ => {}
    }
    value
}

fn resolve(schema: &'static Value) -> (&'static str, &'static Value) {
    match schema["$ref"].as_str() {
        Some(reference) => { let name = reference.rsplit('/').next().unwrap(); (name, &DOCUMENT["components"]["schemas"][name]) }
        None => ("", schema),
    }
}

fn under(loc: &[Value], step: impl Into<Value>) -> Vec<Value> { [loc, &[step.into()]].concat() }

fn check(schema: &'static Value, sent: &Value, loc: &[Value], strip: bool, errors: &mut Vec<Value>) -> Value {
    if let Some(options) = schema["anyOf"].as_array() {
        if sent.is_null() { return Value::Null; }
        return check(&options[0], sent, loc, strip, errors);
    }
    let (name, schema) = resolve(schema);
    let shown = &as_python_writes_it(sent);
    let mut reject = |kind: &str, message: String, ctx: Option<Value>| { errors.push(error(kind, loc, &message, shown, ctx)); Value::Null };
    if let Some(options) = schema["enum"].as_array() {
        if options.contains(sent) { return sent.clone(); }
        let quoted: Vec<_> = options.iter().map(|o| format!("'{}'", o.as_str().unwrap())).collect();
        let (last, first) = quoted.split_last().unwrap();
        let joined = |word: &str| if first.is_empty() { last.clone() } else { format!("{} {word} {last}", first.join(", ")) };
        return reject("enum", format!("Tiene que ser uno de: {}", joined("o")), Some(json!({"expected": joined("or")})));
    }
    match schema["type"].as_str() {
        Some("integer") => match whole_number(sent) {
            Err(kind) => reject(kind, numeros::message_of(kind).into(), None),
            Ok(whole) => match numeros::outside(schema, whole) {
                Some((kind, message, ctx)) => reject(kind, message, Some(ctx)),
                None => if let Whole::Fits(number) = whole { number.into() } else { sent.clone() },
            },
        },
        Some("number") => match real_number(sent) {
            Err(kind) => reject(kind, "Tiene que ser un número".into(), None),
            Ok(real) => match numeros::outside_real(schema, real) {
                Some((kind, message, ctx)) => reject(kind, message, Some(ctx)),
                None => serde_json::from_str(&numeros::python_float(real)).unwrap_or(Value::String(real.to_string())),
            },
        },
        Some("boolean") => match boolean(sent) {
            Ok(yes) => yes.into(),
            Err(kind) => reject(kind, "Tiene que ser true o false".into(), None),
        },
        Some("string") => {
            match schema["format"].as_str() {
                Some("date") => return date(sent).unwrap_or_else(|(kind, ctx)| reject(kind, "Tiene que ser una fecha AAAA-MM-DD".into(), ctx)),
                Some("date-time") => return moment(sent).unwrap_or_else(|(kind, message, ctx)| reject(kind, message.into(), ctx)),
                _ => {}
            }
            let Value::String(text) = sent else { return reject("string_type", "Tiene que ser un texto".into(), None) };
            let text = if strip { text.trim() } else { text };
            let length = text.chars().count() as u64;
            match (schema["minLength"].as_u64(), schema["maxLength"].as_u64(), schema["pattern"].as_str()) {
                (Some(1), _, _) if length < 1 => reject("string_too_short", "No puede quedar vacío".into(), Some(json!({"min_length": 1}))),
                (Some(min), _, _) if length < min => reject("string_too_short", format!("Tiene que tener al menos {min} caracteres"), Some(json!({"min_length": min}))),
                (_, Some(max), _) if length > max => reject("string_too_long", format!("Puede tener hasta {max} caracteres"), Some(json!({"max_length": max}))),
                (_, _, Some(pattern)) if !Regex::new(pattern).unwrap().is_match(text) => reject("string_pattern_mismatch", "No tiene el formato esperado".into(), Some(json!({"pattern": pattern}))),
                _ => text.into(),
            }
        }
        Some("array") => {
            let Value::Array(items) = sent else { return reject("list_type", "Tiene que ser una lista".into(), None) };
            let (min, max) = (schema["minItems"].as_u64(), schema["maxItems"].as_u64());
            let count = items.len() as u64;
            if let Some(max) = max && count > max {
                return reject("too_long", format!("Puede tener hasta {max} elementos"), Some(json!({"field_type": "List", "max_length": max, "actual_length": count})));
            }
            let before = errors.len();
            let clean = items.iter().enumerate().map(|(i, item)| check_item(schema, item, &under(loc, i), errors)).collect();
            if errors.len() > before { return clean; }
            if let Some(min) = min && count < min {
                let message = if min == 1 { "Tiene que tener al menos un elemento".into() } else { format!("Tiene que tener al menos {min} elementos") };
                errors.push(error("too_short", loc, &message, shown, Some(json!({"field_type": "List", "min_length": min, "actual_length": count}))));
            }
            clean
        }
        _ => object(name, schema, sent, loc, errors),
    }
}

fn check_item(list: &'static Value, item: &Value, loc: &[Value], errors: &mut Vec<Value>) -> Value {
    let before = errors.len();
    let value = check(&list["items"], item, loc, false, errors);
    let is_a_weight_limit = list["items"]["type"] == "number";
    if is_a_weight_limit && errors.len() == before { return apply(WEIGHT_DECIMALS, value, &as_python_writes_it(item), loc, errors); }
    value
}

fn object(name: &str, schema: &'static Value, sent: &Value, loc: &[Value], errors: &mut Vec<Value>) -> Value {
    let Value::Object(fields) = sent else {
        errors.push(error("model_attributes_type", loc, "Tiene que ser un objeto JSON", &as_python_writes_it(sent), None));
        return Value::Null;
    };
    let mut clean = Map::new();
    let own = schema["properties"].as_object().unwrap();
    for (field, inner) in own {
        let loc = under(loc, field.as_str());
        match fields.get(field) {
            Some(value) => {
                let before = errors.len();
                let strip = (field == "name" || field == "location") && NAMES_WITHOUT_BORDER_SPACES.contains(&name);
                let mut result = check(inner, value, &loc, strip, errors);
                if errors.len() == before && let Some(rule) = rule_of(name, field) { result = apply(rule, result, &as_python_writes_it(value), &loc, errors); }
                clean.insert(field.clone(), result);
            }
            None if schema["required"].as_array().is_some_and(|r| r.iter().any(|r| r == field)) => errors.push(error("missing", &loc, "Falta este campo", &as_python_writes_it(sent), None)),
            None => if let Some(default) = inner.get("default") { clean.insert(field.clone(), default.clone()); },
        }
    }
    if schema["additionalProperties"] == false {
        for (field, value) in fields.iter().filter(|(field, _)| !own.contains_key(*field)) {
            errors.push(error("extra_forbidden", &under(loc, field.as_str()), "Este campo no existe", &as_python_writes_it(value), None));
        }
    }
    clean.into()
}

fn boolean(sent: &Value) -> Result<bool, &'static str> {
    match sent {
        Value::Bool(yes) => Ok(*yes),
        Value::Number(n) => match n.as_f64() { Some(0.0) => Ok(false), Some(1.0) => Ok(true), Some(real) if real.fract() == 0.0 && real.abs() < 9.2e18 => Err("bool_parsing"), _ => Err("bool_type") },
        Value::String(text) => match text.to_ascii_lowercase().as_str() {
            "0" | "off" | "f" | "false" | "n" | "no" => Ok(false),
            "1" | "on" | "t" | "true" | "y" | "yes" => Ok(true),
            _ => Err("bool_parsing"),
        },
        _ => Err("bool_type"),
    }
}

type Refused = (&'static str, Option<Value>);

fn timestamp(sent: &Value) -> Option<Result<DateTime, ParseError>> {
    match sent {
        Value::String(text) => Some(DateTime::parse_str(text)),
        Value::Number(n) => Some(match n.as_i64() {
            Some(whole) => DateTime::from_timestamp(whole, 0),
            None => { let real = n.as_f64()?; DateTime::from_timestamp(real.floor() as i64, (real.fract().abs() * 1e6).round() as u32) }
        }),
        _ => None,
    }
}

fn date(sent: &Value) -> Result<Value, Refused> {
    if let Value::String(text) = sent && let Ok(date) = Date::parse_str(text) { return Ok(date.to_string().into()); }
    match timestamp(sent) {
        None => Err(("date_type", None)),
        Some(Err(why)) => Err(("date_from_datetime_parsing", Some(json!({"error": why.get_documentation()})))),
        Some(Ok(at)) if (at.time.hour, at.time.minute, at.time.second, at.time.microsecond) == (0, 0, 0, 0) => Ok(at.date.to_string().into()),
        Some(Ok(_)) => Err(("date_from_datetime_inexact", None)),
    }
}

fn moment(sent: &Value) -> Result<Value, (&'static str, &'static str, Option<Value>)> {
    const EXPECTED: &str = "Tiene que ser una fecha y hora ISO 8601";
    let at = match timestamp(sent) {
        None => return Err(("datetime_type", EXPECTED, None)),
        Some(Ok(at)) => at,
        Some(Err(why)) => match sent.as_str().map(Date::parse_str) {
            Some(Ok(date)) => DateTime { date, time: speedate::Time { hour: 0, minute: 0, second: 0, microsecond: 0, tz_offset: None } },
            Some(Err(why)) => return Err(("datetime_from_date_parsing", EXPECTED, Some(json!({"error": why.get_documentation()})))),
            None => return Err(("datetime_parsing", EXPECTED, Some(json!({"error": why.get_documentation()})))),
        },
    };
    let is_unix_time = sent.as_str().is_none_or(|text| text.trim().parse::<f64>().is_ok());
    if at.time.tz_offset.is_none() && !is_unix_time { return Err(("timezone_aware", "Tiene que llevar zona horaria (por ejemplo Z o -04:00)", None)); }
    Ok(at.to_string().into())
}

pub struct Input { pub params: Map<String, Value>, pub body: Value }

pub fn read_json(bytes: &[u8]) -> Result<Value, Vec<Value>> {
    serde_json::from_slice(bytes).map_err(|_| {
        let (at, why) = crate::json_roto::where_python_stops(bytes);
        vec![error("json_invalid", &[json!("body"), json!(at)], "El cuerpo no es un JSON válido", &json!({}), Some(json!({"error": why})))]
    })
}

impl Operation {
    pub fn read_body(&self, bytes: &[u8], content_type: &str) -> Result<Value, Vec<Value>> {
        let kind = content_type.split(';').next().unwrap_or("").trim().to_ascii_lowercase();
        match self.body {
            None => Ok(Value::Null),
            Some(Body::Form(_)) => Ok(form_urlencoded::parse(bytes).filter(|(_, v)| !v.is_empty()).map(|(k, v)| (k.into_owned(), v.into_owned().into())).collect::<Map<_, _>>().into()),
            Some(Body::Json(_)) if bytes.is_empty() => Ok(Value::Null),
            Some(Body::Json(_)) if kind.strip_prefix("application/").is_some_and(|s| s == "json" || s.ends_with("+json")) => read_json(bytes),
            Some(Body::Json(_)) => Ok(String::from_utf8_lossy(bytes).into()),
        }
    }

    pub fn check(&'static self, path: &[String], query: &str, body: Value) -> Result<Input, Vec<Value>> {
        let (mut errors, mut params) = (vec![], Map::new());
        let sent: Vec<_> = form_urlencoded::parse(query.as_bytes()).into_owned().collect();
        let mut path = path.iter();
        for place in ["path", "query"] {
            for parameter in self.parameters.iter().filter(|p| p["in"] == place) {
                let name = parameter["name"].as_str().unwrap();
                let value = if place == "path" { path.next().cloned() } else { sent.iter().rev().find(|(k, _)| k == name).map(|(_, v)| v.clone()) };
                let loc = [json!(place), json!(name)];
                match value {
                    Some(value) => { params.insert(name.into(), check(&parameter["schema"], &value.into(), &loc, false, &mut errors)); }
                    None if parameter["required"] == true => errors.push(error("missing", &loc, "Falta este campo", &Value::Null, None)),
                    None => { params.insert(name.into(), parameter["schema"]["default"].clone()); }
                }
            }
        }
        let loc = [json!("body")];
        let body = match self.body {
            None => Value::Null,
            Some(Body::Json(_)) if body.is_null() => { errors.push(error("missing", &loc, "Falta el cuerpo de la petición", &Value::Null, None)); Value::Null }
            Some(Body::Json(schema)) => check(schema, &body, &loc, false, &mut errors),
            Some(Body::Form(schema)) => {
                let before = errors.len();
                let clean = check(schema, &body, &loc, false, &mut errors);
                for error in &mut errors[before..] { if error["type"] == "missing" { error["input"] = Value::Null; } }
                clean
            }
        };
        if errors.is_empty() { Ok(Input { params, body }) } else { Err(errors) }
    }
}
