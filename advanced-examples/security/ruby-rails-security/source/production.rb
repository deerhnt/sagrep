Rails.application.configure do
  # Vulnerable: TLS enforcement disabled
  config.force_ssl = false
end
