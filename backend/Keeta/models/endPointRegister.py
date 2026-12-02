from dataclasses import dataclass

@dataclass
class GetMerchantURL:
    baseURL: str
    apiKey: str

@dataclass
class EndPointRegister:
    getMerchantURL: GetMerchantURL
    ordersWebhookURL: str
    keetaMerchantId: int

