DEFAULT_COUNTRY = "id"

COUNTRY_PARAMS = {
    "id": {"name": "Indonesia", "domain_engine": "google.co.id", "gl": "id"},
    "us": {"name": "United States", "domain_engine": "google.com", "gl": "us"},
    "gb": {"name": "United Kingdom", "domain_engine": "google.co.uk", "gl": "gb"},
    "sg": {"name": "Singapore", "domain_engine": "google.com.sg", "gl": "sg"},
    "my": {"name": "Malaysia", "domain_engine": "google.com.my", "gl": "my"},
    "th": {"name": "Thailand", "domain_engine": "google.co.th", "gl": "th"},
    "vn": {"name": "Vietnam", "domain_engine": "google.com.vn", "gl": "vn"},
    "ph": {"name": "Philippines", "domain_engine": "google.com.ph", "gl": "ph"},
    "in": {"name": "India", "domain_engine": "google.co.in", "gl": "in"},
    "au": {"name": "Australia", "domain_engine": "google.com.au", "gl": "au"},
    "jp": {"name": "Japan", "domain_engine": "google.co.jp", "gl": "jp"},
    "kr": {"name": "South Korea", "domain_engine": "google.co.kr", "gl": "kr"},
    "cn": {"name": "China", "domain_engine": "google.com", "gl": "cn"},
    "hk": {"name": "Hong Kong", "domain_engine": "google.com.hk", "gl": "hk"},
    "tw": {"name": "Taiwan", "domain_engine": "google.com.tw", "gl": "tw"},
    "de": {"name": "Germany", "domain_engine": "google.de", "gl": "de"},
    "fr": {"name": "France", "domain_engine": "google.fr", "gl": "fr"},
    "nl": {"name": "Netherlands", "domain_engine": "google.nl", "gl": "nl"},
    "ae": {"name": "United Arab Emirates", "domain_engine": "google.ae", "gl": "ae"},
    "sa": {"name": "Saudi Arabia", "domain_engine": "google.com.sa", "gl": "sa"},
    "br": {"name": "Brazil", "domain_engine": "google.com.br", "gl": "br"},
    "ca": {"name": "Canada", "domain_engine": "google.ca", "gl": "ca"},
}


def get_country_params(country_code: str | None) -> tuple[str, dict]:
    code = (country_code or DEFAULT_COUNTRY).strip().lower()
    return code, COUNTRY_PARAMS.get(code, COUNTRY_PARAMS[DEFAULT_COUNTRY])
