from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from app.core.security import validate_password, validate_username_format


class CountryOption(BaseModel):
    code: str
    name: str
    dial_code: str
    currency: str
    currency_symbol: str


class VerificationChannelStatusResponse(BaseModel):
    configured: bool
    enabled: bool = True
    provider: str
    missing_variables: list[str] = Field(default_factory=list)
    message: str


class UsernameCheckResponse(BaseModel):
    username: str
    available: bool
    reason: str | None = None
    suggestions: list[str] = Field(default_factory=list)


class SendEmailOtpRequest(BaseModel):
    email: EmailStr
    full_name: str | None = Field(default=None, max_length=120)
    username: str | None = Field(default=None, max_length=32)
    purpose: Literal['register', 'reset_password', 'change_email'] = 'register'
    attempt_id: str | None = Field(default=None, max_length=64)


class SendEmailOtpResponse(BaseModel):
    attempt_id: str
    email_normalized: str
    expires_in_seconds: int
    resend_cooldown_seconds: int
    message: str


class VerifyEmailOtpRequest(BaseModel):
    attempt_id: str = Field(min_length=8, max_length=64)
    email: EmailStr
    code: str = Field(min_length=6, max_length=8)
    purpose: Literal['register', 'reset_password', 'change_email'] = 'register'


class VerifyOtpResponse(BaseModel):
    verified: bool
    attempt_id: str
    verification_proof: str
    expires_in_seconds: int
    message: str


class SendOtpRequest(BaseModel):
    phone: str = Field(min_length=5, max_length=32)
    country_code: str | None = Field(default=None, max_length=8)
    country: str | None = Field(default=None, min_length=2, max_length=2)
    purpose: Literal['register', 'change_phone', 'reset_password'] = 'register'
    attempt_id: str | None = Field(default=None, max_length=64)


class VerifyOtpRequest(BaseModel):
    attempt_id: str = Field(min_length=8, max_length=64)
    phone: str = Field(min_length=5, max_length=32)
    country_code: str | None = Field(default=None, max_length=8)
    country: str | None = Field(default=None, min_length=2, max_length=2)
    code: str = Field(min_length=4, max_length=10)
    purpose: Literal['register', 'change_phone', 'reset_password'] = 'register'


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    country: str = Field(min_length=2, max_length=2)
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=12, max_length=128)
    confirm_password: str = Field(min_length=12, max_length=128)
    agree_to_terms: bool
    attempt_id: str = Field(min_length=8, max_length=64)
    verification_proof: str = Field(min_length=16, max_length=128)
    phone: str | None = Field(default=None, max_length=32)
    country_code: str | None = Field(default=None, max_length=8)

    @model_validator(mode='after')
    def validate_registration(self) -> 'RegisterRequest':
        validate_username_format(self.username)
        validate_password(self.password)
        if self.password != self.confirm_password:
            raise ValueError('Passwords do not match.')
        if not self.agree_to_terms:
            raise ValueError('Terms and Privacy Policy agreement is required.')
        return self


class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    remember_me: bool = False


class RefreshRequest(BaseModel):
    refresh_token: str | None = None


class LogoutRequest(BaseModel):
    refresh_token: str | None = None


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=20)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=20)
    new_password: str = Field(min_length=12, max_length=128)
    confirm_password: str = Field(min_length=12, max_length=128)

    @model_validator(mode='after')
    def validate_reset(self) -> 'ResetPasswordRequest':
        validate_password(self.new_password)
        if self.new_password != self.confirm_password:
            raise ValueError('Passwords do not match.')
        return self


class ResetPasswordWithEmailOtpRequest(BaseModel):
    email: EmailStr
    attempt_id: str = Field(min_length=8, max_length=64)
    verification_proof: str = Field(min_length=16, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)
    confirm_password: str = Field(min_length=12, max_length=128)

    @model_validator(mode='after')
    def validate_reset(self) -> 'ResetPasswordWithEmailOtpRequest':
        validate_password(self.new_password)
        if self.new_password != self.confirm_password:
            raise ValueError('Passwords do not match.')
        return self


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=12, max_length=128)
    confirm_password: str = Field(min_length=12, max_length=128)
    revoke_other_sessions: bool = True

    @model_validator(mode='after')
    def validate_change(self) -> 'ChangePasswordRequest':
        validate_password(self.new_password)
        if self.new_password != self.confirm_password:
            raise ValueError('Passwords do not match.')
        return self


class AuthTokens(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal['bearer'] = 'bearer'
    expires_in: int


class UserPreferenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    theme: str
    number_format: str
    privacy_hide_balances: bool
    email_alerts: bool
    price_alerts: bool
    market_alerts: bool
    security_alerts: bool
    news_alerts: bool
    default_portfolio_id: str | None = None


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    full_name: str
    email: str
    phone: str | None = None
    country: str
    country_code: str | None = None
    currency: str
    username: str
    avatar_url: str | None = None
    email_verified: bool
    phone_verified: bool
    created_at: datetime
    preferences: UserPreferenceResponse | None = None


class AuthSessionResponse(BaseModel):
    user: UserResponse
    tokens: AuthTokens | None = None
    csrf_token: str
    token_type: Literal['cookie', 'bearer'] = 'cookie'
    expires_in: int
    message: str


class SessionItemResponse(BaseModel):
    id: str
    user_agent: str | None = None
    ip_address: str | None = None
    created_at: datetime
    last_used_at: datetime | None = None
    expires_at: datetime
    is_current: bool


class VerificationState(BaseModel):
    email_verified: bool
    phone_verified: bool
    status: Literal['verified', 'verification_pending']
    message: str
