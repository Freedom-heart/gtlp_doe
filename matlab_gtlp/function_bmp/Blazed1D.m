function [phi] = Blazed1D(DoeParm,if_disp)
if nargin<2
    if_disp = 0;
end

%% DOE param.
if isfield(DoeParm,'theta')
    M = DoeParm.lambda/sind(DoeParm.theta)/DoeParm.pixelSize;
    tmp(1) = asind(DoeParm.lambda/(ceil(M)*DoeParm.pixelSize));
    tmp(2) = asind(DoeParm.lambda/(floor(M)*DoeParm.pixelSize));
    [~,index] = min(DoeParm.theta-tmp);
    theta_target = tmp(index);
    M = round(DoeParm.lambda/sind(tmp(index))/DoeParm.pixelSize);
    disp(['Period: ' num2str(M*DoeParm.pixelSize)])
    disp(['Theta: ' num2str(theta_target),' deg'])
elseif isfield(DoeParm,'period')
    M = round(DoeParm.period/DoeParm.pixelSize);
    theta_target = num2str(asind(DoeParm.lambda/(M*DoeParm.pixelSize)));
    disp(['Period: ' num2str(M*DoeParm.pixelSize)])
    disp(['Theta: ' num2str(theta_target),' deg'])
else
    error('No input theta & period defined!')    
end

% spatial freq
f_doe = 1/DoeParm.pixelSize/M*(-ceil((M-1)/2):1:floor((M-1)/2));
theta = real(asind(f_doe*DoeParm.lambda));

%% Optimization
% initial value (normalized)
phi = linspace(0,2*pi,M);
phi_check = phi;
dphi = 2*pi/255;
if if_disp
    fig = figure('Position',[0 0 400 300]);
end
% start Random Search
for ii=1:DoeParm.runTimes
    ind = randperm(M);
    for jj=1:M
        f0 = loss_func(phi);
        phi(ind(jj)) = mod(phi(ind(jj))+dphi, 2*pi);
        f = loss_func(phi);
        if f>f0
            % worse, go backwards
            phi(ind(jj)) = mod(phi(ind(jj))-2*dphi, 2*pi);
            f = loss_func(phi);
            if f>f0
                % worse, go backwards
                phi(ind(jj)) = mod(phi(ind(jj))+dphi, 2*pi);
            end
        end
    end
    % show progress
    N_check = 10;
    if mod(ii,N_check)==N_check-1
        I = DE(phi);
        order_ind = ord2ind(1,M);
        disp(['Loop# ' num2str(ii)])
        disp(['Rel. Eff: ' num2str(100*I(order_ind)/sum(I)),' %'])
        disp(['Total: ' num2str(100*sum(I(order_ind))/sum(I)),' %'])
        if if_disp
            str = {['Loop # ' num2str(ii)];['Eff.: ' num2str(sum(I(order_ind))/sum(I))]};
            plot_DE(phi,1,'linear',fig,str);
        end
        if sum(abs(phi_check-phi))<1
            break
        else
            phi_check = phi;
        end
    end
end
if if_disp
    close(fig)
end
end

function I = DE(phi)
N = length(phi);
t = exp(1i*phi)/sqrt(N);
T = fftshift(fft(fftshift(t)))/sqrt(N);
I = abs(T).^2;
end

function [eff,order_index] = loss_func(phi)
I = DE(phi);
N = length(phi);
order_index = find(fftshift(0:1:N-1)==1);
eff = -I(order_index);
end


