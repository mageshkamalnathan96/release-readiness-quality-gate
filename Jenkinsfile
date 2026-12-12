// Release readiness gate.
// In a real pipeline this stage runs after the test stages, reading the JUnit XML / Cucumber JSON
// they produced (archived per build). Here it reads the sample history in data/runs.
pipeline {
    agent any
    parameters {
        string(name: 'RELEASE', defaultValue: 'AP Invoice Processing R1.4', description: 'Release name')
        booleanParam(name: 'STRICT', defaultValue: false, description: 'Treat GO WITH CONDITIONS as a failure')
    }
    options { timestamps(); timeout(time: 10, unit: 'MINUTES') }
    stages {
        stage('Set up Python') {
            steps { sh 'python3 -m venv .venv && . .venv/bin/activate && pip install -q -r requirements.txt' }
        }
        stage('Test the gate itself') {
            steps { sh '. .venv/bin/activate && mkdir -p reports && pytest --junitxml=reports/pytest.xml' }
        }
        stage('Release readiness gate') {
            steps {
                script {
                    def strict = params.STRICT ? '--strict' : ''
                    def code = sh(returnStatus: true, script: ". .venv/bin/activate && python -m rrgate.cli --release '${params.RELEASE}' --out reports ${strict}")
                    if (code == 1) {
                        currentBuild.result = 'FAILURE'
                        error('NO-GO: release readiness gates failed. See reports/release_readiness_report.md')
                    } else if (code != 0) {
                        error('Readiness gate could not read its inputs')
                    }
                }
            }
        }
    }
    post {
        always {
            junit allowEmptyResults: true, testResults: 'reports/pytest.xml'
            archiveArtifacts allowEmptyArchive: true, artifacts: 'reports/**'
        }
    }
}
