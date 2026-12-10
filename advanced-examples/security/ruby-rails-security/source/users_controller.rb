require "net/http"
require "openssl"
require "yaml"

class UsersController < ApplicationController
  # Vulnerable: disables CSRF verification
  skip_before_action :verify_authenticity_token

  def search
    # Vulnerable: SQL string interpolation (where + find_by_sql)
    @users = User.where("email = '#{params[:email]}'")
    @by_role = User.find_by_sql("SELECT * FROM users WHERE role = '#{params[:role]}'")

    # Safe: parameterized ActiveRecord query (nonmatching)
    @active = User.where("active = ?", true)
  end

  def update
    # Vulnerable: unrestricted mass assignment
    @user.update(params.permit!)
  end

  def run_action
    # Vulnerable: dynamic dispatch, eval, OS command execution, and unsafe deserialization
    @user.public_send(params[:action_name])
    @computed = eval(params[:filter])
    system("convert #{params[:avatar]} /tmp/thumb.png")
    @state = Marshal.load(cookies[:raw_state])
    @prefs = YAML.load(params[:yaml])
    # Safe: YAML.safe_load (nonmatching)
    @safe_prefs = YAML.safe_load(params[:safe_yaml])
  end

  def fetch_profile
    http = Net::HTTP.new("api.example.com", 443)
    http.use_ssl = true
    # Vulnerable: disables TLS verification
    http.verify_mode = OpenSSL::SSL::VERIFY_NONE
    http.get("/health")
  end
end
