from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.security import create_access_token, hash_password, verify_password
from app.models.entities import Farm, SensorReading, User
from app.schemas.auth import TokenOut, UserLogin, UserOut, UserRegister


router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegister, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == payload.email.lower()).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        full_name=payload.full_name.strip(),
        email=payload.email.lower(),
        hashed_password=hash_password(payload.password),
        role=payload.role,
    )
    db.add(user)
    db.flush()

    # Provision a starter farm + initial simulated baseline reading for new users
    starter_farm = Farm(
        owner_id=user.id,
        name=f"{user.full_name.split()[0]}'s Smart Farm",
        location_name="Mysuru, India",
        current_crop="rice",
        simulation_enabled=True,
    )
    db.add(starter_farm)
    db.flush()

    db.add(
        SensorReading(
            farm_id=starter_farm.id,
            soil_moisture=44.0,
            temperature=26.5,
            humidity=65.0,
            soil_ph=6.5,
            light_intensity=24000.0,
            nitrogen=78.0,
            phosphorus=45.0,
            potassium=40.0,
            rainfall_mm=180.0,
            water_available_liters=starter_farm.water_available_liters,
            source="simulation",
            data_type="simulated",
            device_id=f"{starter_farm.esp32_device_id}-sim",
        )
    )
    db.commit()
    db.refresh(user)

    token = create_access_token(subject=str(user.id))
    return TokenOut(access_token=token, user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenOut)
def login(payload: UserLogin, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    token = create_access_token(subject=str(user.id))
    return TokenOut(access_token=token, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user
