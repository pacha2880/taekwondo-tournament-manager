use serde::Serialize;
use tokio_postgres::Row;
use worker::{postgres_tls::PassthroughTls, *};

#[derive(Serialize)]
struct Category {
    id: i32, tournament_id: i32, discipline: String, gender: String, age_label: String, min_age: i32, max_age: Option<i32>, weight_label: String,
    min_weight: Option<f64>, max_weight: Option<f64>, rounds_to_win: i32, grade_group_id: Option<i32>, grade_group_name: Option<String>, name: String,
    has_bracket: bool, is_festival: bool, area_id: Option<i32>,
}

impl From<Row> for Category {
    fn from(r: Row) -> Self {
        Category {
            id: r.get("id"), tournament_id: r.get("tournament_id"), discipline: r.get("discipline"), gender: r.get("gender"), age_label: r.get("age_label"),
            min_age: r.get("min_age"), max_age: r.get("max_age"), weight_label: r.get("weight_label"), min_weight: r.get("min_weight"),
            max_weight: r.get("max_weight"), rounds_to_win: r.get("rounds_to_win"), grade_group_id: r.get("grade_group_id"),
            grade_group_name: r.get("grade_group_name"), name: r.get("name"), has_bracket: r.get("has_bracket"), is_festival: r.get("is_festival"),
            area_id: r.get("area_id"),
        }
    }
}

fn categories_query() -> &'static str {
    include_str!("../../consultas.sql").split("-- ").find_map(|part| part.strip_prefix("categorias\n")).expect("falta la consulta")
}

fn broken(error: impl std::fmt::Display) -> Error {
    Error::RustError(error.to_string())
}

#[event(fetch)]
async fn main(request: Request, env: Env, _context: Context) -> Result<Response> {
    let url = request.url()?;
    if url.path() == "/health" {
        return Response::ok("ok");
    }
    let tournament_id: i32 = url.query_pairs().find(|(key, _)| key == "tournament_id").and_then(|(_, value)| value.parse().ok()).ok_or_else(|| broken("falta tournament_id"))?;
    let has_registrants = url.query_pairs().any(|(key, value)| key == "has_registrants" && value == "true");
    let hyperdrive = env.hyperdrive("DB")?;
    let socket = Socket::builder().connect(hyperdrive.host(), hyperdrive.port())?;
    let config: tokio_postgres::Config = hyperdrive.connection_string().parse().map_err(broken)?;
    let (client, connection) = config.connect_raw(socket, PassthroughTls).await.map_err(broken)?;
    wasm_bindgen_futures::spawn_local(async move {
        let _ = connection.await;
    });
    let rows = client.query(categories_query(), &[&tournament_id, &has_registrants]).await.map_err(broken)?;
    let categories: Vec<Category> = rows.into_iter().map(Category::from).collect();
    Response::from_json(&categories)
}
