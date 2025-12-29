import yaml

def read_setting_files():
    with open('./settings/settings.yaml', 'r') as file:
        settings = yaml.safe_load(file)
    with open('./settings/resources.yaml', 'r') as file:
        resources = yaml.safe_load(file)
    return settings, resources['error_type_messages'], resources['error_actions']
