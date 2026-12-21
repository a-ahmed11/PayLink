# Deployment Comparison

| Area | Local Docker Compose (selected) | Cloud VM (example: AWS EC2) | Managed containers (example: AWS ECS Fargate) |
|---|---|---|---|
| Cost | Uses an existing team laptop; electricity and internet are the main costs. No cloud bill. | VM, disk, snapshots, public networking and data transfer are billed. A small fixed instance can be inexpensive for a demo but remains payable while running. | Pay for allocated CPU/memory and supporting networking/logging. Often costs more than one small VM for a continuously running student demo. |
| Scaling | Manual; limited by laptop CPU, RAM and network. | Vertical resize or manually add instances and configure a load balancer. | Easier horizontal scaling and service replacement; configuration is more involved. |
| Operations | Simple for the team; Docker Desktop and the laptop must remain available. | Team manages OS updates, Docker, firewall, monitoring and backups. | Provider manages the container host layer; team still manages images, networking, secrets and task configuration. |
| Availability | Depends on the laptop and home/university internet. | Can use cloud availability zones and monitoring, but requires setup. | Can run tasks across zones and replace failed tasks when configured. |
| Risk | Laptop failure, accidental local data loss, or laptop being offline. | Misconfigured security groups, exposed ports, unpatched OS, unexpected cost. | IAM/network misconfiguration, service complexity and unexpected usage cost. |
| Fit for this project | Best for a low-cost classroom demonstration and the required local deployment. | Useful if a publicly reachable demo is needed and the team can maintain a server. | Useful for a later production-like system requiring managed container scheduling. |

## Decision
Local Docker Compose is selected because the assignment explicitly accepts a team
laptop/self-hosted runner, the project is a student demonstration, and it avoids
ongoing cloud charges. A cloud VM is the simplest next step for a public demo.
A managed container service provides better operational scaling but adds concepts
and configuration that are not necessary for the current project.

Cloud prices are intentionally not hard-coded: they change by region, instance
size, runtime, storage and traffic. If the team chooses a cloud option, attach a
dated estimate from the provider calculator rather than presenting an invented
monthly price.
