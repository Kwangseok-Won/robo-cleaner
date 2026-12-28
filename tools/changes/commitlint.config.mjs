export default {
  extends: ['@commitlint/config-conventional'],
  rules: {
    // Preserve names such as Scene, MuJoCo and ROS 2 in Korean subjects.
    'subject-case': [0]
  }
}
