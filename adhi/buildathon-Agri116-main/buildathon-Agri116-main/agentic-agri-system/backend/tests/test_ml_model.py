from app.ml.crop_predictor import get_model_metadata, predict_crop_recommendation


def test_ml_model_metadata_and_deterministic_predictions():
    meta = get_model_metadata()
    assert meta["dataset_samples"] >= 2000
    assert meta["accuracy"] >= 0.90
    assert "rice" in meta["supported_crops"]
    assert "cotton" in meta["supported_crops"]

    # High rainfall + high humidity + moderate NPK => rice
    pred_rice_1 = predict_crop_recommendation(
        nitrogen=82, phosphorus=48, potassium=40, temperature=23.5, humidity=82.5, soil_ph=6.4, rainfall=235.0
    )
    pred_rice_2 = predict_crop_recommendation(
        nitrogen=82, phosphorus=48, potassium=40, temperature=23.5, humidity=82.5, soil_ph=6.4, rainfall=235.0
    )
    assert pred_rice_1["recommended_crop"] == "rice"
    assert pred_rice_1["recommended_crop"] == pred_rice_2["recommended_crop"]
    assert pred_rice_1["confidence_score"] == pred_rice_2["confidence_score"]
    assert len(pred_rice_1["alternatives"]) == 3
    assert pred_rice_1["data_type"] == "estimated"

    # High potassium + high phosphorus + cool/humid => apple or grapes
    pred_fruit = predict_crop_recommendation(
        nitrogen=20, phosphorus=132, potassium=200, temperature=22.5, humidity=92.0, soil_ph=6.0, rainfall=112.0
    )
    assert pred_fruit["recommended_crop"] in {"apple", "grapes"}
    assert pred_fruit["confidence_score"] > 50.0
