from app.core.firebase_client import rtdb
from app.ml.crop_recommender import load_crop_bundle, score_all_vegetables_agronomy
from app.ml.price_predictor import MIN_HISTORY_POINTS, predict_vegetable_prices


def test_vegetable_crop_ml_model_and_price_predictions():
    rtdb.switch_to_memory_mode()

    bundle = load_crop_bundle()
    assert bundle["dataset_samples"] == 2400
    assert bundle["accuracy"] >= 0.88
    assert len(bundle["classes"]) == 12

    # Cool acidic high-K conditions -> Potato suitability > 85% and beats warm Ladies Finger
    potato_scores = score_all_vegetables_agronomy(
        nitrogen=122,
        phosphorus=78,
        potassium=135,
        temperature=18.5,
        humidity=72.0,
        soil_ph=5.6,
        rainfall=85.0,
        soil_moisture=58.0,
        water_availability="Medium",
    )
    assert potato_scores["Potato"]["suitability_score"] > 85.0
    assert potato_scores["Potato"]["suitability_score"] > potato_scores["Ladies Finger"]["suitability_score"]

    # Cool neutral conditions -> Cabbage/Cauliflower score higher than warm-climate Ladies Finger
    cool_scores = score_all_vegetables_agronomy(
        nitrogen=110,
        phosphorus=70,
        potassium=100,
        temperature=19.0,
        humidity=70.0,
        soil_ph=6.3,
        rainfall=85.0,
        soil_moisture=58.0,
        water_availability="Medium",
    )
    assert cool_scores["Cabbage"]["suitability_score"] > cool_scores["Ladies Finger"]["suitability_score"]
    assert cool_scores["Cauliflower"]["suitability_score"] > cool_scores["Ladies Finger"]["suitability_score"]

    # Price prediction must return 7, 15, 30 day horizons when history >= 14 days
    pred = predict_vegetable_prices("Tomato", market="Mandya", persist_to_firebase=True)
    assert pred.sufficient_history is True
    assert pred.history_points_used >= MIN_HISTORY_POINTS
    assert [h.horizon_days for h in pred.horizons] == [7, 15, 30]
    assert pred.confidence_r2 is not None
    assert "ESTIMATE ONLY" in pred.disclaimer

    # Test insufficient history rejection: insert tiny 5-day series
    rtdb.set(
        "historical_price_data/TestVeg",
        {
            f"d{i}": {
                "vegetable": "TestVeg",
                "commodity_raw": "TestVeg",
                "min_price_quintal": 1000.0,
                "max_price_quintal": 1400.0,
                "modal_price_quintal": 1200.0 + i * 10,
                "market_name": "Mandya",
                "district": "Mandya",
                "state": "Karnataka",
                "arrival_date": f"2026-11-0{i+1}",
                "source": "test",
                "is_live": False,
            }
            for i in range(5)
        },
    )
    short_pred = predict_vegetable_prices("TestVeg", market="Mandya", persist_to_firebase=False)
    assert short_pred.sufficient_history is False
    assert short_pred.horizons == []
